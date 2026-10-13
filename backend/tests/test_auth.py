import time

import jwt
import pytest

from app import __version__
from app.auth import COOKIE_NAME
from app.config import settings


def test_health_is_public(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/languages"),
        ("GET", "/api/search?q=album"),
        ("GET", "/api/album/MPRE_test"),
        ("POST", "/api/download"),
        ("GET", "/api/download/missing/result"),
        ("GET", "/api/stream/playlist/1"),
    ],
)
def test_protected_routes_reject_anonymous_requests(client, method, path):
    assert client.request(method, path).status_code == 401


def test_login_sets_cookie_and_logout_revokes_session(client):
    assert client.get("/api/auth/me").json() == {"authenticated": False}
    response = client.post(
        "/api/auth/login",
        json={"username": "test-user", "password": "test-password"},
    )
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Max-Age=3600" in cookie
    assert client.get("/api/auth/me").json() == {
        "authenticated": True,
        "username": "test-user",
    }
    assert client.get("/api/languages").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").json() == {"authenticated": False}
    assert client.get("/api/languages").status_code == 401


@pytest.mark.parametrize(
    "username,password",
    [("wrong-user", "test-password"), ("test-user", "wrong-password"), ("", "")],
)
def test_invalid_credentials_do_not_create_a_session(client, username, password):
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 401
    assert COOKIE_NAME not in client.cookies


@pytest.mark.parametrize("kind", ["malformed", "expired", "wrong-signature"])
def test_invalid_tokens_are_rejected(client, kind):
    token = "not-a-jwt"
    if kind != "malformed":
        token = jwt.encode(
            {"sub": "test-user", "exp": int(time.time()) + (-60 if kind == "expired" else 60)},
            settings.secret_key if kind == "expired" else "another-signing-key-at-least-32-bytes-long",
            algorithm="HS256",
        )
    client.cookies.set(COOKIE_NAME, token)
    assert client.get("/api/auth/me").json() == {"authenticated": False}
    assert client.get("/api/languages").status_code == 401


def test_https_configuration_sets_secure_cookie(client, monkeypatch):
    monkeypatch.setattr(settings, "cookie_secure", True)
    response = client.post(
        "/api/auth/login",
        json={"username": "test-user", "password": "test-password"},
    )
    assert "Secure" in response.headers["set-cookie"]
