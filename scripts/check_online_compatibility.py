"""Check live YouTube compatibility without downloading media.

Run from the repository root with the backend environment activated:
    python scripts/check_online_compatibility.py

Use --skip-audio-extraction for searches, album metadata and links only.
This is intentionally outside pytest discovery and the release workflow.
"""
import argparse
from importlib.metadata import version
import json
from pathlib import Path
import platform
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app import youtube_music as music
from app.routes.stream import _extract_stream


DEFAULT_QUERY = "Daft Punk"
DEFAULT_ALBUM_URL = "https://music.youtube.com/playlist?list=OLAK5uy_kNhM2yaBTOVwrcZJepB1C9P3-n5_Sfy5c"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_album_search(query, language):
    albums = music.clean_search_results(music.search_albums(query, language))
    require(any(row.get("browseId") and row.get("title") not in (None, "N/A") for row in albums),
            "Album search returned no usable results")
    return {"results": len(albums)}


def check_artist_search(query, language):
    artists = music.clean_artist_results(music.search_artists(query, language))
    require(any(row.get("browseId") and row.get("name") not in (None, "N/A") for row in artists),
            "Artist search returned no usable results")
    return {"results": len(artists)}


def check_album(album_url, language, track_index):
    browse_id = music.resolve_album_browse_id(album_url, language)
    require(browse_id, "Could not resolve the album link")
    album = music.get_album_details(browse_id, language)
    require(isinstance(album, dict) and album.get("title"), "Album lookup returned no metadata")
    tracks = album.get("tracks") or []
    require(len(tracks) >= track_index, "Album does not contain the requested track")
    require(tracks[track_index - 1].get("title"), "Selected track has no title")
    playlist_id = album.get("audioPlaylistId")
    require(isinstance(playlist_id, str) and playlist_id, "Album has no audio playlist")
    # Also exercise playlist -> browse resolution when the supplied input was
    # a direct /browse/ URL that did not itself need an upstream lookup.
    resolved = music.resolve_album_browse_id(f"https://music.youtube.com/playlist?list={playlist_id}", language)
    require(resolved == browse_id, "Album playlist no longer resolves to the same album")
    return {"title": album["title"], "tracks": len(tracks), "playlistId": playlist_id}


def check_stream(playlist_id, track_index):
    # Exercise the production extraction path. It calls extract_info with
    # download=False; do not fetch the returned media URL or run ffmpeg.
    url, _headers, metadata = _extract_stream(playlist_id, track_index)
    parsed = urlsplit(url)
    require(parsed.scheme in ("http", "https") and parsed.netloc, "Extractor returned no HTTP audio URL")
    require(metadata.get("codec") not in (None, "none"), "Extractor returned no audio codec")
    return metadata  # Keep expiring media URLs and request headers out of reports.


def run_checks(query, album_url, languages, track_index, *, skip_audio_extraction=False):
    report = {
        "scope": "metadata-only" if skip_audio_extraction else "full",
        "python": platform.python_version(),
        "packages": {name: version(name) for name in ("ytmusicapi", "yt-dlp", "requests")},
        "checks": [],
    }

    def record(name, callback):
        print(f"Checking {name}...", flush=True)
        try:
            details = callback()
        except Exception as error:
            # Errors can contain signed URLs; report the failure without those.
            message = re.sub(r"https?://\S+", "[URL]", str(error))[:500]
            report["checks"].append({"name": name, "status": "failed", "error": f"{type(error).__name__}: {message}"})
            print(f"FAIL {name}: {type(error).__name__}: {message}", flush=True)
            return None
        report["checks"].append({"name": name, "status": "passed", "details": details})
        print(f"PASS {name}", flush=True)
        return details

    playlist_id = None
    for language in languages:
        record(f"album search ({language})", lambda: check_album_search(query, language))
        record(f"artist search ({language})", lambda: check_artist_search(query, language))
        album = record(f"album lookup and link resolution ({language})", lambda: check_album(album_url, language, track_index))
        if album and playlist_id is None:
            playlist_id = album["playlistId"]

    if skip_audio_extraction:
        reason = "Excluded by --skip-audio-extraction; audio playback/download compatibility was not checked"
        report["checks"].append({"name": "audio URL extraction", "status": "skipped", "reason": reason})
        print(f"SKIP audio URL extraction: {reason}", flush=True)
    elif playlist_id:
        record("audio URL extraction", lambda: check_stream(playlist_id, track_index))
    else:
        report["checks"].append({"name": "audio URL extraction", "status": "skipped", "error": "No album lookup succeeded"})
    # Only the explicitly excluded stage is exempt from the success condition.
    # All requested checks, including blocked/skipped ones, must pass.
    report["ok"] = all(
        check["status"] == "passed"
        for check in report["checks"]
        if not (skip_audio_extraction and check["name"] == "audio URL extraction")
    )
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", default=DEFAULT_QUERY, help="Shared album/artist search query (usually an artist name)")
    parser.add_argument("--album-url", default=DEFAULT_ALBUM_URL, help="Public YouTube Music album link or ID")
    parser.add_argument("--languages", default="en,ko", help="Comma-separated ytmusicapi language codes")
    parser.add_argument("--track-index", type=int, default=1, help="One-based album track to validate and optionally extract, without downloading")
    parser.add_argument("--skip-audio-extraction", action="store_true", help="Check searches, album metadata and links only; explicitly report audio extraction as skipped")
    parser.add_argument("--report", type=Path, help="Optional JSON report path")
    args = parser.parse_args(argv)
    languages = list(dict.fromkeys(item.strip() for item in args.languages.split(",") if item.strip()))
    if not languages or any(language not in music.supported_lang for language in languages):
        parser.error("Use supported language codes, e.g. --languages en,ko")
    if not args.query.strip() or not args.album_url.strip() or args.track_index < 1:
        parser.error("Supply a nonempty query/album URL and a positive track index")

    report = run_checks(
        args.query, args.album_url, languages, args.track_index,
        skip_audio_extraction=args.skip_audio_extraction,
    )
    rendered = json.dumps(report, indent=2, ensure_ascii=True)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
    print(rendered, flush=True)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
