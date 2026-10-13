import asyncio
import io
import json
import zipfile
from unittest.mock import AsyncMock, Mock

import pytest

from app.routes import download
from app.jobs import Job


@pytest.mark.parametrize(
    "changes,status",
    [({"format": "exe"}, 400), ({"trackIndices": []}, 422), ({"trackIndices": ["invalid"]}, 422)],
)
def test_invalid_download_requests_create_no_job(authenticated_client, jobs, monkeypatch, changes, status):
    worker = AsyncMock()
    monkeypatch.setattr(download, "_run_job", worker)
    response = authenticated_client.post(
        "/api/download", json={"playlistId": "playlist", "trackIndices": [1], **changes}
    )
    assert response.status_code == status
    assert list(jobs.data_dir.iterdir()) == []
    worker.assert_not_called()


def test_download_starts_with_requested_tracks_and_metadata(authenticated_client, jobs, monkeypatch):
    worker = AsyncMock()
    monkeypatch.setattr(download, "_run_job", worker)
    album = {"title": "Album: Live/2026", "tracks": [{"title": "First"}, {"title": "Second"}]}
    response = authenticated_client.post("/api/download", json={
        "playlistId": "playlist", "trackIndices": [2], "format": "flac", "albumDetails": album,
    })
    assert response.status_code == 200
    job = jobs.get(response.json()["jobId"])
    assert job is not None
    assert job.out_dir.is_dir()
    assert job.zip_name == "Album_ Live_2026.zip"
    worker.assert_called_once()
    requested_job, request, metadata = worker.call_args.args
    assert requested_job is job
    assert request.playlistId == "playlist"
    assert request.trackIndices == [2]
    assert request.format == "flac"
    assert metadata == album


def test_cancellation_signals_worker_and_rejects_completed_jobs(authenticated_client, jobs):
    job = jobs.create()
    assert authenticated_client.post(f"/api/download/{job.id}/cancel").json() == {"cancelled": True}
    assert job.cancelled
    job.status = "done"
    assert authenticated_client.post(f"/api/download/{job.id}/cancel").status_code == 409


def test_result_requires_existing_completed_job(authenticated_client, jobs):
    assert authenticated_client.get("/api/download/missing/result").status_code == 404
    job = jobs.create()
    assert authenticated_client.get(f"/api/download/{job.id}/result").status_code == 409
    job.status = "done"
    assert authenticated_client.get(f"/api/download/{job.id}/result").status_code == 404


@pytest.mark.parametrize("count", [1, 2])
def test_result_delivers_files_then_cleans_up(authenticated_client, jobs, count):
    job = jobs.create(zip_name="Test Album.zip")
    contents = {f"track-{i}.mp3": f"audio-{i}".encode() for i in range(count)}
    for name, content in contents.items():
        path = job.out_dir / name
        path.write_bytes(content)
        job.files.append(path)
    job.status = "done"
    response = authenticated_client.get(f"/api/download/{job.id}/result")
    assert response.status_code == 200
    if count == 1:
        assert response.content == contents["track-0.mp3"]
        assert "track-0.mp3" in response.headers["content-disposition"]
    else:
        assert response.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            assert {name: archive.read(name) for name in archive.namelist()} == contents
        assert not (jobs.data_dir / f"{job.id}.zip").exists()
    assert jobs.get(job.id) is None
    assert not job.out_dir.exists()


@pytest.mark.parametrize("status", ["done", "error", "cancelled"])
def test_terminal_progress_event_closes_stream(authenticated_client, jobs, status):
    job = jobs.create()
    job.status = status
    job.percent = 100
    job.label = "Finished"
    job.error = "Download failed" if status == "error" else None
    response = authenticated_client.get(f"/api/download/{job.id}/events")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line.removeprefix("data: ")) for line in response.text.splitlines() if line.startswith("data: ")]
    expected = {"percent": 100, "label": "Finished", "status": status}
    if status == "error":
        expected["error"] = "Download failed"
    assert events == [expected]


def test_progress_stream_emits_changed_states_until_completion(jobs):
    job = jobs.create()

    async def consume():
        response = await download.events(job.id)
        events = response.body_iterator
        received = [json.loads((await anext(events)).removeprefix("data: "))]
        job.percent, job.label = 35, "Downloading"
        received.append(json.loads((await anext(events)).removeprefix("data: ")))
        job.percent, job.label = 95, "Tagging"
        received.append(json.loads((await anext(events)).removeprefix("data: ")))
        job.percent, job.label, job.status = 100, "Finished", "done"
        received.append(json.loads((await anext(events)).removeprefix("data: ")))
        with pytest.raises(StopAsyncIteration):
            await anext(events)
        return received

    assert asyncio.run(consume()) == [
        {"percent": 0, "label": "", "status": "running"},
        {"percent": 35, "label": "Downloading", "status": "running"},
        {"percent": 95, "label": "Tagging", "status": "running"},
        {"percent": 100, "label": "Finished", "status": "done"},
    ]


@pytest.mark.parametrize("outcome", ["done", "cancelled", "error"])
def test_progress_stream_does_not_mix_old_fields_with_terminal_status(jobs, monkeypatch, outcome):
    error = "Traceback: upstream unavailable" if outcome == "error" else None

    class FinishingDuringRead(Job):
        published = False

        def __getattribute__(self, name):
            value = super().__getattribute__(name)
            if name == "label" and not self.published:
                # Finish after the old label has been read but before the SSE
                # snapshot is complete. The writer publishes status last.
                self.published = True
                self.percent = 100
                self.label = "Final message"
                self.error = error
                self.status = outcome
            return value

    job = FinishingDuringRead(id="job", out_dir=jobs.data_dir, percent=40, label="Still downloading")
    monkeypatch.setattr(jobs, "get", lambda _job_id: job)

    async def consume():
        response = await download.events(job.id)
        return [json.loads(event.removeprefix("data: ")) async for event in response.body_iterator]

    terminal = {"percent": 100, "label": "Final message", "status": outcome}
    if error:
        terminal["error"] = error
    assert asyncio.run(consume())[-1] == terminal


def test_download_fetches_album_metadata_when_only_browse_id_is_supplied(authenticated_client, jobs, monkeypatch):
    album = {"title": "Fetched Album", "tracks": [{"title": "Track"}]}
    get_album = Mock(return_value=album)
    worker = AsyncMock()
    monkeypatch.setattr(download, "get_album_details", get_album)
    monkeypatch.setattr(download, "_run_job", worker)
    response = authenticated_client.post("/api/download", json={
        "playlistId": "playlist", "trackIndices": [1], "browseId": "MPRE_test", "lang": "ko",
    })
    assert response.status_code == 200
    get_album.assert_called_once_with("MPRE_test", "ko")
    assert worker.call_args.args[2] == album
    assert jobs.get(response.json()["jobId"]).zip_name == "Fetched Album.zip"
