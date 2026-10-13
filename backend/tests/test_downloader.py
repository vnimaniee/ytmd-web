from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

from app import downloader
from app.jobs import Job


@pytest.fixture
def audio_paths(tmp_path):
    incoming = tmp_path / "incoming"
    output = tmp_path / "output"
    incoming.mkdir()
    output.mkdir()
    source = incoming / "Track.mp3"
    source.write_bytes(b"downloaded audio")
    return source, output


def test_postprocessor_uses_original_playlist_index_and_album_cover(audio_paths, monkeypatch):
    source, output = audio_paths
    cover = source.parent / "album_cover.jpg"
    cover.write_bytes(b"album cover")
    (source.parent / "cover.png").write_bytes(b"fallback cover")
    album = {
        "title": "Album", "artists": [{"name": "Album Artist"}],
        "year": "2026", "trackCount": 3,
        "tracks": [
            {"title": "First"}, {"title": "Second"},
            {"title": "Third", "artists": [{"name": "Singer"}, {"name": "Guest"}]},
        ],
    }
    tag = Mock()
    monkeypatch.setattr(downloader, "tag_audio", tag)
    info = {"filepath": str(source), "playlist_index": 3}

    downloader.TagAudioPP(None, output, album).run(info)

    tag.assert_called_once_with(source, {
        "title": "Third", "artist": "Singer, Guest", "album": "Album",
        "album_artist": "Album Artist", "track_number": 3, "total_tracks": 3, "year": "2026",
    }, cover)
    assert not source.exists()
    assert (output / source.name).read_bytes() == b"downloaded audio"


def test_postprocessor_preserves_existing_files_on_multiple_collisions(audio_paths, monkeypatch):
    source, output = audio_paths
    (output / "Track.mp3").write_bytes(b"first download")
    (output / "Track (1).mp3").write_bytes(b"second download")
    monkeypatch.setattr(downloader, "tag_audio", Mock())

    downloader.TagAudioPP(None, output).run({"filepath": str(source)})

    assert {path.name: path.read_bytes() for path in output.iterdir()} == {
        "Track.mp3": b"first download", "Track (1).mp3": b"second download",
        "Track (2).mp3": b"downloaded audio",
    }


@pytest.mark.parametrize("index", [None, 0, 2])
def test_missing_track_metadata_does_not_tag_with_another_track(audio_paths, monkeypatch, index):
    source, output = audio_paths
    tag = Mock()
    monkeypatch.setattr(downloader, "tag_audio", tag)
    downloader.TagAudioPP(None, output, {"tracks": [{"title": "Wrong track"}]}).run({
        "filepath": str(source), "playlist_index": index,
    })
    tag.assert_not_called()
    assert (output / source.name).exists()


@pytest.mark.parametrize("failure", [NotImplementedError("unsupported"), ValueError("bad metadata")])
def test_tagging_failure_keeps_downloaded_audio(audio_paths, monkeypatch, failure):
    source, output = audio_paths
    cover = source.parent / "cover.png"
    cover.write_bytes(b"cover")
    tag = Mock(side_effect=failure)
    monkeypatch.setattr(downloader, "tag_audio", tag)

    downloader.TagAudioPP(None, output).run({"filepath": str(source)})

    tag.assert_called_once_with(source, {}, cover)
    assert (output / source.name).read_bytes() == b"downloaded audio"


@pytest.fixture
def fake_download(monkeypatch):
    def install(callback):
        class FakeYoutubeDL:
            def __init__(self, options):
                self.params = options
                self.closed = False
                self.postprocessor = None

            def __enter__(self):
                return self

            def __exit__(self, *_):
                self.closed = True

            def add_post_processor(self, processor, when):
                assert when == "post_process"
                self.postprocessor = processor

            def download(self, urls):
                callback(self, urls)

        factory = Mock(side_effect=FakeYoutubeDL)
        monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", factory)
        return factory
    return install


def test_download_progress_tracks_selected_items_and_filters_final_files(tmp_path, fake_download):
    job = Job(id="job", out_dir=tmp_path)
    snapshots = []
    instances = []

    def perform(ydl, urls):
        instances.append(ydl)
        assert urls == ["https://youtube.com/playlist?list=OLAK5uy_test"]
        assert ydl.params["playlist_items"] == "2,5"
        assert ydl.params["postprocessors"][0]["preferredcodec"] == "flac"
        assert ydl.postprocessor.save_path == str(tmp_path)
        hook = ydl.params["progress_hooks"][0]
        hook({"status": "downloading", "total_bytes": 100, "downloaded_bytes": 50,
              "info_dict": {"artist": "Singer", "track": "Second"}})
        snapshots.append((job.percent, job.label))
        hook({"status": "finished", "info_dict": {"artist": "Singer", "track": "Second"}})
        snapshots.append((job.percent, job.label))
        hook({"status": "downloading", "total_bytes_estimate": 200, "downloaded_bytes": 100})
        snapshots.append((job.percent, job.label))
        hook({"status": "finished", "info_dict": {"title": "Fifth"}})
        (tmp_path / "b.flac").write_bytes(b"second")
        (tmp_path / "a.FLAC").write_bytes(b"first")
        (tmp_path / "cover.jpg").write_bytes(b"not audio")
        (tmp_path / "unfinished.part").write_bytes(b"incomplete")

    fake_download(perform)
    downloader.run_download(job, "OLAK5uy_test", [2, 5], "flac")

    assert snapshots == [
        (23, "Downloading 1/2: Singer - Second (50%)"),
        (47, "Processing 1/2: Singer - Second"),
        (71, "Downloading track 2/2 (50%)"),
    ]
    assert job.status == "done"
    assert job.percent == 100
    assert job.label == "Successfully downloaded 2 track(s)!"
    assert [path.name for path in job.files] == ["a.FLAC", "b.flac"]
    assert instances[0].closed
    assert not Path(instances[0].params["outtmpl"]["default"]).parent.exists()


@pytest.mark.parametrize("cancelled", [True, False], ids=["cancel", "error"])
def test_failed_download_cleans_temporary_directory_and_sets_terminal_state(tmp_path, fake_download, cancelled):
    job = Job(id="job", out_dir=tmp_path)
    instances = []

    def perform(ydl, _urls):
        instances.append(ydl)
        directory = Path(ydl.params["outtmpl"]["default"]).parent
        (directory / "partial.mp3.part").write_bytes(b"partial")
        if cancelled:
            job.cancelled = True
            ydl.params["progress_hooks"][0]({"status": "downloading"})
        else:
            raise RuntimeError("upstream unavailable")

    fake_download(perform)
    downloader.run_download(job, "playlist", [1], "mp3")

    assert job.status == ("cancelled" if cancelled else "error")
    assert job.percent < 100
    assert job.files == []
    if cancelled:
        assert job.error is None
    else:
        assert "upstream unavailable" in job.error
    assert instances[0].closed
    assert not Path(instances[0].params["outtmpl"]["default"]).parent.exists()


@pytest.mark.parametrize("outcome", ["done", "cancelled", "error"])
def test_terminal_status_publishes_complete_result(tmp_path, fake_download, outcome):
    snapshots = []

    class ObservedJob(Job):
        def __setattr__(self, name, value):
            super().__setattr__(name, value)
            if name == "status" and value in ("done", "cancelled", "error"):
                # Observe at publication time, before the worker can write any
                # later fields. This reproduces the race without thread timing.
                snapshots.append({
                    "status": value, "percent": self.percent, "label": self.label,
                    "error": self.error, "files": list(self.files),
                })

    job = ObservedJob(id="job", out_dir=tmp_path)

    def perform(ydl, _urls):
        hook = ydl.params["progress_hooks"][0]
        hook({"status": "downloading", "total_bytes": 100, "downloaded_bytes": 40})
        if outcome == "cancelled":
            job.cancelled = True
            hook({"status": "downloading"})
        elif outcome == "error":
            raise RuntimeError("upstream unavailable")
        else:
            (tmp_path / "track.mp3").write_bytes(b"audio")

    fake_download(perform)
    downloader.run_download(job, "playlist", [1], "mp3")

    expected_label = {
        "done": "Successfully downloaded 1 track(s)!",
        "cancelled": "Download cancelled.",
        "error": "An error occurred during processing.",
    }[outcome]
    assert snapshots == [{
        "status": outcome, "percent": 100 if outcome == "done" else 38,
        "label": expected_label, "error": job.error,
        "files": [tmp_path / "track.mp3"] if outcome == "done" else [],
    }]
    if outcome == "error":
        assert job.error.startswith("Traceback (most recent call last):")
        assert "RuntimeError: upstream unavailable" in job.error
    else:
        assert job.error is None


@pytest.mark.parametrize("cover_fails", [False, True])
def test_album_cover_download_uses_high_resolution_and_is_optional(tmp_path, monkeypatch, fake_download, cover_fails):
    job = Job(id="job", out_dir=tmp_path)
    get = Mock(return_value=SimpleNamespace(content=b"cover bytes"))
    if cover_fails:
        get.side_effect = requests.Timeout("cover timed out")
    monkeypatch.setattr(downloader.requests, "get", get)

    def perform(ydl, _urls):
        cover = Path(ydl.params["outtmpl"]["default"]).parent / "album_cover.jpg"
        if cover_fails:
            assert not cover.exists()
        else:
            assert cover.read_bytes() == b"cover bytes"
        (tmp_path / "track.mp3").write_bytes(b"audio")

    fake_download(perform)
    downloader.run_download(job, "playlist", [1], "mp3", {
        "thumbnails": [{"url": "https://lh3.googleusercontent.com/album=w100-h100"}],
    })
    get.assert_called_once_with("https://lh3.googleusercontent.com/album=w1200-h1200-l90-rj", timeout=30)
    assert job.status == "done"
