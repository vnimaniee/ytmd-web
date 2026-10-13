import re
import json
import asyncio
import zipfile
import logging

from fastapi import APIRouter, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse, FileResponse

from ..config import settings
from ..schemas import DownloadRequest, DownloadStarted, ALLOWED_FORMATS
from ..jobs import job_manager
from ..downloader import run_download
from ..youtube_music import get_album_details

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/download", tags=["download"])

# Limit concurrent heavy downloads (yt-dlp + ffmpeg are CPU/IO bound).
_semaphore = asyncio.Semaphore(settings.max_concurrent_downloads)


def _sanitize(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name or '').strip().rstrip('.')
    return name or "download"


async def _run_job(job, req: DownloadRequest, album_details):
    async with _semaphore:
        await asyncio.to_thread(
            run_download, job, req.playlistId, req.trackIndices, req.format, album_details
        )


@router.post("", response_model=DownloadStarted)
async def start_download(req: DownloadRequest):
    if req.format not in ALLOWED_FORMATS:
        raise HTTPException(status_code=400, detail=f"Unsupported format: {req.format}")

    # Prefer client-supplied album details (already fetched for display); else
    # re-fetch by browseId so tagging still works.
    album_details = req.albumDetails
    if album_details is None and req.browseId:
        album_details = get_album_details(req.browseId, req.lang)

    zip_name = None
    if album_details and album_details.get("title"):
        zip_name = _sanitize(album_details["title"]) + ".zip"

    job = job_manager.create(zip_name=zip_name)
    asyncio.create_task(_run_job(job, req, album_details))
    logger.info(f"Started download job {job.id} ({len(req.trackIndices)} tracks, {req.format})")
    return DownloadStarted(jobId=job.id)


@router.get("/{job_id}/events")
async def events(job_id: str):
    if not job_manager.get(job_id):
        raise HTTPException(status_code=404, detail="Job not found")

    async def gen():
        last = None
        while True:
            j = job_manager.get(job_id)
            if not j:
                break
            # The worker publishes terminal status after its final fields.
            # Read that marker first so older fields cannot accompany a newer
            # terminal status when the worker finishes during this snapshot.
            status = j.status
            snapshot = (j.percent, j.label, status)
            if snapshot != last:
                last = snapshot
                payload = {"percent": snapshot[0], "label": snapshot[1], "status": snapshot[2]}
                if snapshot[2] == "error":
                    payload["error"] = j.error
                yield f"data: {json.dumps(payload)}\n\n"
            # The worker can finish while a yielded event is being sent. Only
            # close after the terminal snapshot itself has reached the client.
            if snapshot[2] in ("done", "error", "cancelled"):
                break
            await asyncio.sleep(0.25)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@router.post("/{job_id}/cancel")
async def cancel(job_id: str):
    if not job_manager.cancel(job_id):
        raise HTTPException(status_code=409, detail="Job not cancellable")
    return {"cancelled": True}


@router.get("/{job_id}/result")
async def result(job_id: str, background: BackgroundTasks):
    job = job_manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != "done":
        raise HTTPException(status_code=409, detail=f"Job not ready ({job.status})")
    if not job.files:
        raise HTTPException(status_code=404, detail="No files produced")

    # Single track -> serve the file directly.
    if len(job.files) == 1:
        f = job.files[0]
        background.add_task(job_manager.cleanup, job_id)
        return FileResponse(path=str(f), filename=f.name, media_type="application/octet-stream")

    # Multiple tracks -> bundle into a zip, then clean everything up.
    zip_name = job.zip_name or "download.zip"
    zip_path = job.out_dir.parent / f"{job_id}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in job.files:
            zf.write(f, arcname=f.name)

    def _cleanup():
        try:
            zip_path.unlink(missing_ok=True)
        finally:
            job_manager.cleanup(job_id)

    background.add_task(_cleanup)
    return FileResponse(path=str(zip_path), filename=zip_name, media_type="application/zip")
