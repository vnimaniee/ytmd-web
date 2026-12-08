from unittest.mock import Mock

from app.routes import search


def test_search_normalizes_localized_results(authenticated_client, monkeypatch):
    raw = [{
        "browseId": "MPRE_test",
        "title": "Test Album",
        "type": "앨범",
        "artists": [{"name": "앨범"}, {"name": "Artist"}, {"name": "2026년"}],
    }]
    upstream = Mock(return_value=raw)
    monkeypatch.setattr(search, "search_albums", upstream)
    response = authenticated_client.get("/api/search", params={"q": "음악 & album", "lang": "ko"})
    assert response.status_code == 200
    upstream.assert_called_once_with("음악 & album", "ko")
    assert response.json() == {"results": [{
        "browseId": "MPRE_test", "title": "Test Album", "type": "앨범",
        "artists": "Artist", "year": "2026",
    }]}
    assert len(raw[0]["artists"]) == 3


def test_search_reports_upstream_failure(authenticated_client, monkeypatch):
    monkeypatch.setattr(search, "search_albums", Mock(side_effect=RuntimeError("upstream failed")))
    response = authenticated_client.get("/api/search?q=album")
    assert response.status_code == 502
    assert response.json() == {"detail": "Search failed"}


def test_empty_search_is_rejected_before_calling_upstream(authenticated_client, monkeypatch):
    upstream = Mock()
    monkeypatch.setattr(search, "search_albums", upstream)
    assert authenticated_client.get("/api/search?q=").status_code == 422
    upstream.assert_not_called()


def test_missing_album_returns_404(authenticated_client, monkeypatch):
    monkeypatch.setattr(search, "get_album_details", Mock(return_value=None))
    assert authenticated_client.get("/api/album/missing").status_code == 404


def test_unresolvable_link_returns_400(authenticated_client, monkeypatch):
    monkeypatch.setattr(search, "resolve_album_browse_id", Mock(return_value=None))
    assert authenticated_client.get("/api/resolve?url=invalid").status_code == 400


def test_album_art_rejects_disallowed_hosts(authenticated_client, monkeypatch):
    get_mock = Mock()
    monkeypatch.setattr(search.requests, "get", get_mock)
    for bad_url in [
        "http://yt3.googleusercontent.com/cover=w544",
        "https://example.com/image.jpg",
        "https://169.254.169.254/latest/meta-data/",
        "https://evilgoogleusercontent.com/cover.jpg",
    ]:
        response = authenticated_client.get("/api/art", params={"url": bad_url})
        assert response.status_code == 400
    get_mock.assert_not_called()


def test_album_art_proxies_google_cdn_image(authenticated_client, monkeypatch):
    upstream_resp = Mock(
        status_code=200,
        content=b"\x89PNG\r\n\x1a\n",
        headers={"content-type": "image/png; charset=utf-8"},
    )
    get_mock = Mock(return_value=upstream_resp)
    monkeypatch.setattr(search.requests, "get", get_mock)

    url = "https://yt3.googleusercontent.com/abc=w544-h544-l90-rj"
    response = authenticated_client.get("/api/art", params={"url": url})
    assert response.status_code == 200
    assert response.content == b"\x89PNG\r\n\x1a\n"
    assert response.headers["content-type"] == "image/png"
    get_mock.assert_called_once_with(url, timeout=15)


def test_album_art_returns_502_on_upstream_error(authenticated_client, monkeypatch):
    monkeypatch.setattr(search.requests, "get", Mock(return_value=Mock(status_code=403, headers={})))
    response = authenticated_client.get(
        "/api/art",
        params={"url": "https://lh3.googleusercontent.com/abc=w544"},
    )
    assert response.status_code == 502
