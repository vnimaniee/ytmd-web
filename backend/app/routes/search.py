import logging
from urllib.parse import urlparse

import requests
from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import Response

from ..youtube_music import (
    search_albums,
    search_artists,
    get_album_details,
    get_artist_discography,
    clean_search_results,
    clean_artist_results,
    resolve_album_browse_id,
    supported_lang,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["search"])


@router.get("/languages")
def languages():
    """Search languages supported by ytmusicapi (for the language selector)."""
    return {"languages": supported_lang}


@router.get("/search")
def search(q: str = Query(..., min_length=1), lang: str | None = None):
    try:
        raw = search_albums(q, lang)
    except Exception as e:
        logger.error(f"Search failed: {e}")
        raise HTTPException(status_code=502, detail="Search failed")
    return {"results": clean_search_results(raw)}


@router.get("/artists")
def artists(q: str = Query(..., min_length=1), lang: str | None = None):
    """Search for artists (used by the separate 'artist search' mode)."""
    try:
        raw = search_artists(q, lang)
    except Exception as e:
        logger.error(f"Artist search failed: {e}")
        raise HTTPException(status_code=502, detail="Artist search failed")
    return {"results": clean_artist_results(raw)}


@router.get("/artist/{channel_id}/albums")
def artist_albums(channel_id: str, lang: str | None = None):
    """Full discography (albums + singles) for an artist.

    Surfaces 1-track singles that YT Music's album search omits.
    """
    return {"results": get_artist_discography(channel_id, lang)}


@router.get("/resolve")
def resolve(url: str = Query(..., min_length=1), lang: str | None = None):
    """Resolve a pasted YT Music URL/ID into an album browseId.

    Lets users reach single-track singles (which YT Music omits from album
    search) by pasting a link/ID, then reusing the normal album/download flow.
    """
    browse_id = resolve_album_browse_id(url, lang)
    if not browse_id:
        raise HTTPException(
            status_code=400,
            detail="Could not resolve a YouTube Music album from the input",
        )
    return {"browseId": browse_id}


_ALLOWED_ART_HOSTS = ("googleusercontent.com", "ggpht.com", "ytimg.com")


def _is_allowed_art_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    return any(host == domain or host.endswith(f".{domain}") for domain in _ALLOWED_ART_HOSTS)


@router.get("/art")
def album_art(url: str = Query(..., min_length=1)):
    """Proxy Google CDN artwork so the browser avoids cross-origin/Referer blocks."""
    if not _is_allowed_art_url(url):
        raise HTTPException(status_code=400, detail="Unsupported artwork URL")
    try:
        upstream = requests.get(url, timeout=15)
    except requests.RequestException as e:
        logger.warning(f"Artwork fetch failed: {e}")
        raise HTTPException(status_code=502, detail="Failed to fetch artwork")
    if upstream.status_code != 200:
        raise HTTPException(status_code=502, detail="Failed to fetch artwork")
    content_type = (upstream.headers.get("content-type") or "image/jpeg").split(";")[0].strip()
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=502, detail="Upstream did not return an image")
    return Response(
        content=upstream.content,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/album/{browse_id}")
def album(browse_id: str, lang: str | None = None):
    details = get_album_details(browse_id, lang)
    if not details:
        raise HTTPException(status_code=404, detail="Album not found")
    return details
