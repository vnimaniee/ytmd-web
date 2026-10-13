import logging
import time

import jwt
import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import __version__
from app.auth import COOKIE_NAME
from app.config import Settings, settings


@pytest.fixture(scope="module")
def encoded_password():
    return PasswordHasher().hash("해시 비밀번호🔐")


@pytest.mark.parametrize(
    "source,use_hash,use_plaintext,expected_warning",
    [
        ("environment", False, False, "Plaintext password authentication is enabled."),
        ("environment", False, True, "Plaintext password authentication is enabled."),
        ("dotenv", False, True, "Plaintext password authentication is enabled."),
        ("environment", True, False, None),
        ("dotenv", True, False, None),
        ("environment", True, True, "APP_PASSWORD_HASH is configured, but plaintext APP_PASSWORD is still set."),
        ("dotenv", True, True, "APP_PASSWORD_HASH is configured, but plaintext APP_PASSWORD is still set."),
    ],
)
def test_password_configuration_warning_is_logged_once_at_startup_without_secrets(
    source, use_hash, use_plaintext, expected_warning, encoded_password, tmp_path, monkeypatch, caplog,
):
    from app import main

    monkeypatch.delenv("APP_PASSWORD", raising=False)
    monkeypatch.delenv("APP_PASSWORD_HASH", raising=False)
    plaintext = "startup-private-password"
    values = {}
    if use_hash:
        values["APP_PASSWORD_HASH"] = encoded_password
    if use_plaintext:
        values["APP_PASSWORD"] = plaintext
    env_file = None
    if source == "dotenv":
        env_file = tmp_path / ".env"
        env_file.write_text("".join(f"{key}='{value}'\n" for key, value in values.items()), encoding="utf-8")
    else:
        for key, value in values.items():
            monkeypatch.setenv(key, value)
    monkeypatch.setattr(main, "settings", Settings(_env_file=env_file))

    with caplog.at_level(logging.WARNING, logger=main.logger.name):
        with TestClient(main.app) as test_client:
            for _ in range(2):
                assert test_client.get("/healthz").status_code == 200
    warnings = [record.getMessage() for record in caplog.records if record.levelno >= logging.WARNING]
    if expected_warning is None:
        assert warnings == []
    else:
        assert len(warnings) == 1
        assert expected_warning in warnings[0]
        assert "APP_PASSWORD_HASH" in warnings[0]
        assert "remove app_password" in warnings[0].lower()
    assert plaintext not in caplog.text
    assert encoded_password not in caplog.text


@pytest.mark.parametrize("password", ["해시 비밀번호🔐", "wrong-password", "legacy-password", "hash-itself"])
def test_hash_takes_priority_over_plaintext(client, monkeypatch, encoded_password, password):
    monkeypatch.setattr(settings, "app_password_hash", SecretStr(encoded_password), raising=False)
    monkeypatch.setattr(settings, "app_password", "legacy-password")
    submitted = encoded_password if password == "hash-itself" else password
    response = client.post(
        "/api/auth/login", json={"username": "test-user", "password": submitted},
    )
    expected = 200 if password == "해시 비밀번호🔐" else 401
    assert response.status_code == expected
    assert (COOKIE_NAME in client.cookies) == (expected == 200)
    assert encoded_password not in response.text


@pytest.mark.parametrize("username,password", [("legacy-user", "legacy-password"), ("사용자", "비밀번호🔐")])
def test_legacy_password_still_works_without_hash(client, monkeypatch, username, password):
    monkeypatch.setattr(settings, "app_password_hash", None, raising=False)
    monkeypatch.setattr(settings, "app_username", username)
    monkeypatch.setattr(settings, "app_password", password)
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    assert response.json() == {"username": username}
    client.cookies.clear()
    assert client.post("/api/auth/login", json={"username": username, "password": password + "wrong"}).status_code == 401


def test_invalid_hash_never_falls_back_to_plaintext(client, monkeypatch):
    # Simulate an invalid runtime value even though Settings rejects it at startup.
    monkeypatch.setattr(settings, "app_password_hash", SecretStr("not-an-argon2-hash"), raising=False)
    monkeypatch.setattr(settings, "app_password", "legacy-password")
    response = client.post(
        "/api/auth/login", json={"username": "test-user", "password": "legacy-password"},
    )
    assert response.status_code == 401
    assert COOKIE_NAME not in client.cookies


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
