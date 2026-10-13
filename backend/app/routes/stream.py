"""In-browser audio streaming: proxy a track's audio through the backend.

Unlike the download pipeline (yt-dlp + ffmpeg -> file), this resolves a single
track's direct audio URL with yt-dlp and relays the bytes to an <audio> element,
with HTTP Range support so the browser can seek. No transcoding — the original
bestaudio stream (usually opus/webm or m4a) is passed through as-is.

Tracks are addressed by (audioPlaylistId, 1-based index), NOT by videoId: the
app talks to ytmusicapi unauthenticated, and in that mode get_album() returns
null videoIds. The download path already works around this by driving yt-dlp
with the album's audioPlaylistId + playlist_items, and the same positional
mapping (playlist item N == album track N) is reused here.

Proxying (rather than redirecting the browser to the googlevideo URL) avoids
CORS, IP-binding and short-lived-URL problems. The resolved URL is cached
briefly because a single <audio> element issues many Range requests.

Single-process assumption, same as jobs.py: the URL cache is in-memory.
"""
import time
import logging
import threading

import requests
import yt_dlp
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/stream", tags=["stream"])

# googlevideo URLs are time-limited; keep the cache well under their lifetime.
_URL_TTL_SECONDS = 30 * 60
_CHUNK = 64 * 1024

# "playlist_id:index" -> (url, http_headers, meta, expires_at)
_url_cache: dict[str, tuple[str, dict, dict, float]] = {}
_cache_lock = threading.Lock()


class _UpstreamStreamingResponse(StreamingResponse):
    """Own the upstream connection for the whole ASGI response lifetime."""

    def __init__(self, content, upstream, **kwargs):
        super().__init__(content, **kwargs)
        self.upstream = upstream

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            # A sync body generator's finally may run much later on disconnect,
            # or never start if the client leaves before the first audio chunk.
            self.upstream.close()


def _meta_from(fmt: dict) -> dict:
    """Extract the display-worthy audio properties from a yt-dlp format/entry."""
    abr = fmt.get("abr") or fmt.get("tbr")
    return {
        "codec": fmt.get("acodec") or None,
        "bitrate": round(abr) if abr else None,  # kbps
        "ext": fmt.get("ext") or None,
        "sampleRate": fmt.get("asr") or None,  # Hz
        "channels": fmt.get("audio_channels") or None,
    }


def _extract_stream(playlist_id: str, index: int) -> tuple[str, dict, dict]:
    """Resolve one playlist item to (url, yt-dlp headers, audio meta).

    Blocking (network + signature deciphering) — runs in a threadpool worker.
    """
    ydl_opts = {
        "format": "bestaudio/best",
        "quiet": True,
        "no_warnings": True,
        "playlist_items": str(index),
    }
    playlist_url = f"https://youtube.com/playlist?list={playlist_id}"
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(playlist_url, download=False)

    entries = info.get("entries") or []
    entry = entries[0] if entries else info  # single-item selection

    url = entry.get("url")
    headers = entry.get("http_headers") or {}
    meta = _meta_from(entry)

    # Fallback: pick the best audio-only format directly from the list.
    if not url:
        audio = [
            f for f in entry.get("formats", [])
            if f.get("url") and f.get("acodec") not in (None, "none") and f.get("vcodec") == "none"
        ]
        audio.sort(key=lambda f: f.get("abr") or 0)
        if audio:
            best = audio[-1]
            url = best["url"]
            headers = best.get("http_headers") or headers
            meta = _meta_from(best)

    if not url:
        raise HTTPException(status_code=502, detail="Could not resolve an audio stream")
    return url, headers, meta


def _get_stream(playlist_id: str, index: int) -> tuple[str, dict, dict]:
    """Return a (possibly cached) resolved (url, headers, meta) for a track."""
    key = f"{playlist_id}:{index}"
    now = time.time()
    with _cache_lock:
        hit = _url_cache.get(key)
        if hit and hit[3] > now:
            return hit[0], hit[1], hit[2]

    url, headers, meta = _extract_stream(playlist_id, index)
    with _cache_lock:
        _url_cache[key] = (url, headers, meta, time.time() + _URL_TTL_SECONDS)
    return url, headers, meta


def _invalidate(playlist_id: str, index: int) -> None:
    with _cache_lock:
        _url_cache.pop(f"{playlist_id}:{index}", None)


def _open_upstream(url: str, base_headers: dict, range_header: str | None):
    up_headers = dict(base_headers)
    if range_header:
        up_headers["Range"] = range_header
    return requests.get(url, headers=up_headers, stream=True, timeout=30)


# Sync def (threadpool): yt-dlp resolution is blocking. Returns the resolved
# audio properties for display — separate from the byte stream, which the
# <audio> element fetches directly and JS can't read headers from.
@router.get("/{playlist_id}/{index}/info")
def stream_info(playlist_id: str, index: int):
    if not playlist_id or len(playlist_id) > 128 or index < 1:
        raise HTTPException(status_code=400, detail="Invalid stream target")
    _url, _headers, meta = _get_stream(playlist_id, index)
    return meta


# Sync def so FastAPI runs this in a threadpool: yt-dlp resolution and the
# blocking requests stream must not run on the event loop.
@router.get("/{playlist_id}/{index}")
def stream(playlist_id: str, index: int, request: Request):
    if not playlist_id or len(playlist_id) > 128 or index < 1:
        raise HTTPException(status_code=400, detail="Invalid stream target")

    range_header = request.headers.get("range")
    url, headers, _meta = _get_stream(playlist_id, index)
    resp = _open_upstream(url, headers, range_header)

    # A stale/expired URL comes back as 403/410 — re-resolve once and retry.
    if resp.status_code in (403, 410):
        resp.close()
        _invalidate(playlist_id, index)
        url, headers, _meta = _get_stream(playlist_id, index)
        resp = _open_upstream(url, headers, range_header)

    if resp.status_code >= 400:
        code = resp.status_code
        resp.close()
        raise HTTPException(status_code=502, detail=f"Upstream stream error ({code})")

    def body():
        try:
            for chunk in resp.iter_content(chunk_size=_CHUNK):
                if chunk:
                    yield chunk
        except Exception:
            # Client disconnect / upstream reset — nothing to recover, just stop.
            pass

    relay_headers = {"Accept-Ranges": "bytes"}
    for h in ("Content-Range", "Content-Length"):
        if h in resp.headers:
            relay_headers[h] = resp.headers[h]

    media_type = resp.headers.get("Content-Type", "audio/webm")
    return _UpstreamStreamingResponse(
        body(),
        upstream=resp,
        status_code=resp.status_code,  # 206 when a Range was requested, else 200
        headers=relay_headers,
        media_type=media_type,
    )
