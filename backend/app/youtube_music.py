"""YouTube Music API access.

Ported from the desktop app's `app/youtube_api.py`. The desktop version picked
a language from the system locale; here the language is an explicit per-request
parameter (the frontend sends it). YTMusic clients are cached per language so we
don't rebuild one on every request.
"""
import re
import logging

from ytmusicapi import YTMusic
from ytmusicapi.exceptions import YTMusicUserError

logger = logging.getLogger(__name__)

supported_lang = ['zh_TW', 'tr', 'hi', 'es', 'ar', 'de', 'fr', 'it', 'nl', 'ja', 'ur', 'ko', 'zh_CN', 'pt', 'en', 'ru']


def get_ytmusicapi_lang(language: str) -> str:
    if not language:
        raise YTMusicUserError("Unsupported Language")
    if language in supported_lang:
        return language
    elif language.split('_')[0] in supported_lang:
        return language.split('_')[0]
    else:
        raise YTMusicUserError("Unsupported Language")


_clients: dict[str, YTMusic] = {}


def get_client(language: str | None) -> YTMusic:
    try:
        lang = get_ytmusicapi_lang(language) if language else 'en'
    except YTMusicUserError:
        lang = 'en'
    if lang not in _clients:
        logger.debug(f"Creating YTMusic client for language: {lang}")
        _clients[lang] = YTMusic(language=lang)
    return _clients[lang]


def search_albums(query: str, language: str | None = None):
    """Search for albums. Returns the raw ytmusicapi result list."""
    if not query:
        return []
    logger.debug(f"Searching albums with query={query!r} lang={language!r}")
    return get_client(language).search(query, filter="albums", limit=50)


def get_album_details(browse_id: str, language: str | None = None):
    """Get full album details by browseId. Returns None on failure."""
    if not browse_id:
        return None
    logger.debug(f"Getting album details for browse_id={browse_id}")
    try:
        return get_client(language).get_album(browseId=browse_id)
    except Exception as e:
        logger.error(f"Error getting album details: {e}")
        return None


def clean_search_results(results):
    """Normalise raw album search results into flat rows for the UI.

    Mirrors the cleanup the desktop app did in MainWindow.on_search_finished
    (app/ui.py): pull a 4-digit year out of the trailing 'artist' entry, and
    drop a leading artist entry that merely repeats the album type.
    """
    cleaned = []
    for album in results or []:
        artists_list = list(album.get('artists') or [])
        year = album.get('year')
        album_type = album.get('type')

        if not year and artists_list:
            last_artist_name = artists_list[-1]['name']
            if re.match(r'^\d{4}[년年]?', last_artist_name):
                year = last_artist_name.replace('년', '').replace('年', '')
                artists_list = artists_list[:-1]

        if artists_list and artists_list[0]['name'] == album_type:
            artists_list = artists_list[1:]

        artists = ', '.join([a['name'] for a in artists_list]) or 'N/A'

        cleaned.append({
            'browseId': album.get('browseId'),
            'title': album.get('title', 'N/A'),
            'artists': artists,
            'year': str(year) if year else 'N/A',
            'type': album_type or 'N/A',
        })
    return cleaned
