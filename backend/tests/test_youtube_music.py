from copy import deepcopy
from unittest.mock import Mock

import pytest

from app import youtube_music as music


@pytest.mark.parametrize("value", ["MPRE_test", " https://music.youtube.com/browse/MPRE_test?hl=ko "])
def test_album_browse_id_does_not_need_network(monkeypatch, value):
    client = Mock()
    monkeypatch.setattr(music, "get_client", client)
    assert music.resolve_album_browse_id(value, "ko") == "MPRE_test"
    client.assert_not_called()


@pytest.mark.parametrize("value", [
    "OLAK5uy_test", "https://music.youtube.com/playlist?list=OLAK5uy_test",
    "https://www.youtube.com/watch?v=abcdefghijk&list=OLAK5uy_test",
])
def test_album_playlist_resolution_takes_priority_over_video(monkeypatch, value):
    client = Mock()
    client.get_album_browse_id.return_value = "MPRE_test"
    get_client = Mock(return_value=client)
    monkeypatch.setattr(music, "get_client", get_client)
    assert music.resolve_album_browse_id(value, "ko") == "MPRE_test"
    get_client.assert_called_once_with("ko")
    client.get_album_browse_id.assert_called_once_with("OLAK5uy_test")
    client.get_watch_playlist.assert_not_called()


@pytest.mark.parametrize("value", [
    "abcdefghijk", "https://music.youtube.com/watch?v=abcdefghijk",
    "https://youtu.be/abcdefghijk?t=30", "https://youtube.com/watch/abcdefghijk",
])
def test_video_links_resolve_the_song_album(monkeypatch, value):
    client = Mock()
    client.get_watch_playlist.return_value = {"tracks": [{"album": {"id": "MPRE_song"}}]}
    monkeypatch.setattr(music, "get_client", Mock(return_value=client))
    assert music.resolve_album_browse_id(value, "en") == "MPRE_song"
    client.get_watch_playlist.assert_called_once_with(videoId="abcdefghijk", limit=1)


@pytest.mark.parametrize("result", [{}, {"tracks": []}, {"tracks": [{"album": None}]}])
def test_video_without_album_returns_no_match(monkeypatch, result):
    client = Mock()
    client.get_watch_playlist.return_value = result
    monkeypatch.setattr(music, "get_client", Mock(return_value=client))
    assert music.resolve_album_browse_id("abcdefghijk") is None


@pytest.mark.parametrize("value", ["OLAK5uy_test", "abcdefghijk"])
def test_link_resolution_failure_is_reported_as_no_match(monkeypatch, value):
    client = Mock()
    client.get_album_browse_id.side_effect = RuntimeError("upstream unavailable")
    client.get_watch_playlist.side_effect = RuntimeError("upstream unavailable")
    monkeypatch.setattr(music, "get_client", Mock(return_value=client))
    assert music.resolve_album_browse_id(value) is None


@pytest.mark.parametrize("value", ["", " ", "https://example.com/invalid"])
def test_unrecognized_input_never_uses_network(monkeypatch, value):
    client = Mock()
    monkeypatch.setattr(music, "get_client", client)
    assert music.resolve_album_browse_id(value) is None
    client.assert_not_called()


def test_search_normalization_preserves_input_and_handles_missing_fields():
    raw = [{"browseId": "MPRE_test", "title": "Album", "type": "앨범", "artists": [
        {"name": "앨범"}, {"name": "Singer"}, {"name": "2026년"},
    ]}, {"year": 2025, "artists": None}]
    original = deepcopy(raw)
    assert music.clean_search_results(raw) == [
        {"browseId": "MPRE_test", "title": "Album", "artists": "Singer", "year": "2026", "type": "앨범"},
        {"browseId": None, "title": "N/A", "artists": "N/A", "year": "2025", "type": "N/A"},
    ]
    assert raw == original
    assert music.clean_search_results(None) == []


def test_artist_normalization_skips_missing_ids_and_uses_largest_thumbnail():
    assert music.clean_artist_results([
        {"artist": "Unlinked"},
        {"browseId": "UC_test", "artist": "Singer", "thumbnails": [{"url": "small"}, {"url": "large"}]},
        {"browseId": "UC_missing"},
    ]) == [
        {"browseId": "UC_test", "name": "Singer", "thumbnail": "large"},
        {"browseId": "UC_missing", "name": "N/A", "thumbnail": None},
    ]
    assert music.clean_artist_results(None) == []
