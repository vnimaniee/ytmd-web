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


def resolve_album_browse_id(url_or_id: str, language: str | None = None) -> str | None:
    """Resolve a pasted YouTube Music URL/ID into an album browseId (MPRE...).

    Single-track singles are excluded from YT Music's album-search results, so
    they can't be found via the normal search flow. This lets a user paste a
    link/ID instead, which we turn into an album browseId and feed into the
    existing /api/album + download path.

    Handles, in order of preference:
      - an MPRE album browseId (from a /browse/ URL or pasted bare)
      - an OLAK5uy_ album playlist id (from a ?list= / playlist URL) -> get_album_browse_id
      - a bare watch URL/videoId (no list) -> best-effort album lookup via watch playlist

    Returns the browseId, or None if nothing resolvable was found.
    """
    if not url_or_id:
        return None
    text = url_or_id.strip()

    # 1) MPRE album browseId, e.g. https://music.youtube.com/browse/MPREb_xxx or pasted bare
    m = re.search(r'MPRE[\w-]+', text)
    if m:
        return m.group(0)

    # 2) OLAK album-playlist id, e.g. ?list=OLAK5uy_xxx (playlist or watch URL)
    m = re.search(r'OLAK5uy_[\w-]+', text)
    if m:
        olak = m.group(0)
        try:
            return get_client(language).get_album_browse_id(olak)
        except Exception as e:
            logger.error(f"Error resolving album browseId from playlist {olak}: {e}")
            return None

    # 3) bare watch URL/videoId (no list param) -> best-effort lookup of the song's album
    m = re.search(r'(?:[?&]v=|youtu\.be/|/watch/)([\w-]{11})', text)
    if not m and re.fullmatch(r'[\w-]{11}', text):
        m = re.fullmatch(r'[\w-]{11}', text)
    if m:
        video_id = m.group(1) if m.re.groups else m.group(0)
        try:
            watch = get_client(language).get_watch_playlist(videoId=video_id, limit=1)
            tracks = watch.get("tracks") or []
            album = (tracks[0].get("album") if tracks else None) or {}
            return album.get("id")
        except Exception as e:
            logger.error(f"Error resolving album browseId from videoId {video_id}: {e}")
            return None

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
