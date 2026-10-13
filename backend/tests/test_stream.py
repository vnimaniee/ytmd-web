import asyncio
from unittest.mock import MagicMock, Mock, call

import pytest
from fastapi import HTTPException, Request
from starlette.requests import ClientDisconnect

from app.routes import stream


@pytest.fixture(autouse=True)
def empty_stream_cache():
    stream._url_cache.clear()
    yield
    stream._url_cache.clear()


def upstream(status=200, chunks=(b"audio",), headers=None):
    response = Mock(status_code=status, headers=headers or {})
    response.iter_content.return_value = iter(chunks)
    return response


def test_proxy_relays_range_status_headers_and_closes_connection(authenticated_client, monkeypatch):
    base_headers = {"User-Agent": "extractor-agent", "Referer": "https://youtube.com/"}
    monkeypatch.setattr(stream, "_extract_stream", Mock(return_value=("https://media.test/audio", base_headers, {})))
    source = upstream(206, [b"first", b"", b"last"], {
        "Content-Type": "audio/mp4", "Content-Range": "bytes 20-28/100", "Content-Length": "9",
    })
    get = Mock(return_value=source)
    monkeypatch.setattr(stream.requests, "get", get)

    response = authenticated_client.get("/api/stream/playlist/2", headers={"Range": "bytes=20-28"})

    assert response.status_code == 206
    assert response.content == b"firstlast"
    assert response.headers["content-range"] == "bytes 20-28/100"
    assert response.headers["content-length"] == "9"
    assert response.headers["content-type"] == "audio/mp4"
    assert response.headers["accept-ranges"] == "bytes"
    get.assert_called_once_with("https://media.test/audio", headers={
        **base_headers, "Range": "bytes=20-28",
    }, stream=True, timeout=30)
    assert "Range" not in base_headers
    source.close.assert_called_once()


@pytest.mark.parametrize("expired_status", [403, 410])
def test_expired_url_is_closed_invalidated_and_retried_once(authenticated_client, monkeypatch, expired_status):
    resolve = Mock(side_effect=[
        ("https://media.test/expired", {"User-Agent": "old"}, {}),
        ("https://media.test/fresh", {"User-Agent": "new"}, {}),
    ])
    monkeypatch.setattr(stream, "_extract_stream", resolve)
    expired = upstream(expired_status)
    fresh = upstream(206)
    get = Mock(side_effect=[expired, fresh])
    monkeypatch.setattr(stream.requests, "get", get)

    response = authenticated_client.get("/api/stream/playlist/3", headers={"Range": "bytes=10-"})

    assert response.status_code == 206
    assert response.content == b"audio"
    assert resolve.call_args_list == [call("playlist", 3), call("playlist", 3)]
    assert get.call_args_list == [
        call("https://media.test/expired", headers={"User-Agent": "old", "Range": "bytes=10-"}, stream=True, timeout=30),
        call("https://media.test/fresh", headers={"User-Agent": "new", "Range": "bytes=10-"}, stream=True, timeout=30),
    ]
    expired.close.assert_called_once()
    expired.iter_content.assert_not_called()
    fresh.close.assert_called_once()
    assert stream._get_stream("playlist", 3)[0] == "https://media.test/fresh"
    assert resolve.call_count == 2


@pytest.mark.parametrize("statuses", [[403, 403], [410, 410], [500], [416]])
def test_upstream_failure_returns_502_and_closes_every_response(authenticated_client, monkeypatch, statuses):
    resolve = Mock(return_value=("https://media.test/audio", {}, {}))
    monkeypatch.setattr(stream, "_extract_stream", resolve)
    responses = [upstream(status) for status in statuses]
    get = Mock(side_effect=responses)
    monkeypatch.setattr(stream.requests, "get", get)

    response = authenticated_client.get("/api/stream/playlist/1")

    assert response.status_code == 502
    assert response.json() == {"detail": f"Upstream stream error ({statuses[-1]})"}
    assert get.call_count == len(statuses)
    for source in responses:
        source.close.assert_called_once()
        source.iter_content.assert_not_called()


def test_connection_is_closed_when_upstream_body_fails(authenticated_client, monkeypatch):
    monkeypatch.setattr(stream, "_extract_stream", Mock(return_value=("https://media.test/audio", {}, {})))

    def broken_body():
        yield b"partial"
        raise OSError("connection reset")

    source = upstream()
    source.iter_content.return_value = broken_body()
    monkeypatch.setattr(stream.requests, "get", Mock(return_value=source))
    response = authenticated_client.get("/api/stream/playlist/1")
    assert response.content == b"partial"
    source.close.assert_called_once()


@pytest.mark.parametrize("disconnect_at", ["http.response.start", "http.response.body"])
def test_connection_is_closed_when_client_disconnects(monkeypatch, disconnect_at):
    monkeypatch.setattr(stream, "_extract_stream", Mock(return_value=("https://media.test/audio", {}, {})))
    source = upstream(chunks=[b"first", b"second"])
    monkeypatch.setattr(stream.requests, "get", Mock(return_value=source))
    response = stream.stream("playlist", 1, Request({"type": "http", "headers": []}))

    async def disconnect():
        disconnected = asyncio.Event()

        async def receive():
            await disconnected.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            if message["type"] == disconnect_at:
                disconnected.set()
                await asyncio.sleep(0)

        await response({"type": "http", "asgi": {"spec_version": "2.0"}}, receive, send)
        # Assert before asyncio.run shuts down generators: loop shutdown must
        # not hide a response that remains open after the request has ended.
        source.close.assert_called_once()

    asyncio.run(disconnect())


def test_connection_is_closed_when_asgi_send_fails(monkeypatch):
    monkeypatch.setattr(stream, "_extract_stream", Mock(return_value=("https://media.test/audio", {}, {})))
    source = upstream()
    monkeypatch.setattr(stream.requests, "get", Mock(return_value=source))
    response = stream.stream("playlist", 1, Request({"type": "http", "headers": []}))

    async def disconnect():
        async def send(_message):
            raise OSError("client disconnected")

        with pytest.raises(ClientDisconnect):
            await response({"type": "http", "asgi": {"spec_version": "2.4"}}, None, send)
        source.close.assert_called_once()

    asyncio.run(disconnect())


def test_cached_stream_is_reused_until_expiry_and_is_separate_per_track(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(stream.time, "time", lambda: clock[0])
    resolve = Mock(side_effect=[("first", {}, {}), ("second", {}, {}), ("renewed", {}, {})])
    monkeypatch.setattr(stream, "_extract_stream", resolve)

    assert stream._get_stream("playlist", 1)[0] == "first"
    assert stream._get_stream("playlist", 2)[0] == "second"
    clock[0] += stream._URL_TTL_SECONDS - 1
    assert stream._get_stream("playlist", 1)[0] == "first"
    clock[0] += 1
    assert stream._get_stream("playlist", 1)[0] == "renewed"
    assert resolve.call_args_list == [call("playlist", 1), call("playlist", 2), call("playlist", 1)]


@pytest.mark.parametrize("suffix", ["", "/info"])
def test_invalid_stream_target_never_calls_extractor(authenticated_client, monkeypatch, suffix):
    resolve = Mock()
    monkeypatch.setattr(stream, "_extract_stream", resolve)
    for target in ("playlist/0", f"{'x' * 129}/1"):
        assert authenticated_client.get(f"/api/stream/{target}{suffix}").status_code == 400
    resolve.assert_not_called()


@pytest.mark.parametrize("playlist", [True, False])
def test_extractor_resolves_selected_track_without_downloading(monkeypatch, playlist):
    entry = {
        "url": "https://media.test/audio", "http_headers": {"User-Agent": "test"},
        "acodec": "opus", "abr": 129.6, "asr": 48000, "audio_channels": 2, "ext": "webm",
    }
    ydl = MagicMock()
    ydl.__enter__.return_value.extract_info.return_value = {"entries": [entry]} if playlist else entry
    factory = Mock(return_value=ydl)
    monkeypatch.setattr(stream.yt_dlp, "YoutubeDL", factory)

    url, headers, metadata = stream._extract_stream("OLAK5uy_test", 4)

    assert url == entry["url"]
    assert headers == entry["http_headers"]
    assert metadata == {"codec": "opus", "bitrate": 130, "sampleRate": 48000, "channels": 2, "ext": "webm"}
    assert factory.call_args.args[0]["playlist_items"] == "4"
    ydl.__enter__.return_value.extract_info.assert_called_once_with(
        "https://youtube.com/playlist?list=OLAK5uy_test", download=False,
    )
    ydl.__exit__.assert_called_once()


def test_extractor_fallback_chooses_audio_only_format(monkeypatch):
    ydl = MagicMock()
    ydl.__enter__.return_value.extract_info.return_value = {"entries": [{
        "http_headers": {"Referer": "https://youtube.com/"},
        "formats": [
            {"url": "video", "vcodec": "avc1", "acodec": "aac", "abr": 999},
            {"url": "low", "vcodec": "none", "acodec": "opus", "abr": 64},
            {"url": "best", "vcodec": "none", "acodec": "opus", "abr": 160, "ext": "webm"},
            {"url": "silent", "vcodec": "none", "acodec": "none", "abr": 999},
        ],
    }]}
    monkeypatch.setattr(stream.yt_dlp, "YoutubeDL", Mock(return_value=ydl))
    url, headers, metadata = stream._extract_stream("playlist", 1)
    assert url == "best"
    assert headers == {"Referer": "https://youtube.com/"}
    assert metadata["bitrate"] == 160


def test_extractor_without_playable_audio_reports_502(monkeypatch):
    ydl = MagicMock()
    ydl.__enter__.return_value.extract_info.return_value = {"entries": [{}]}
    monkeypatch.setattr(stream.yt_dlp, "YoutubeDL", Mock(return_value=ydl))
    with pytest.raises(HTTPException) as caught:
        stream._extract_stream("playlist", 1)
    assert caught.value.status_code == 502
