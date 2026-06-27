import logging

from fastapi import APIRouter, Query, HTTPException

from ..youtube_music import (
    search_albums,
    get_album_details,
    clean_search_results,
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


@router.get("/album/{browse_id}")
def album(browse_id: str, lang: str | None = None):
    details = get_album_details(browse_id, lang)
    if not details:
        raise HTTPException(status_code=404, detail="Album not found")
    return details
