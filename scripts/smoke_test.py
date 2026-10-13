"""Verify a locally built Docker image without contacting YouTube or GHCR.

Usage: python scripts/smoke_test.py ytmd-web:test
Requires Python 3.14 and a running Docker engine; no Python packages needed.
"""
import argparse
from http.cookiejar import CookieJar
import json
import re
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPCookieProcessor, Request, build_opener
import uuid


def docker(*args, **kwargs):
    return subprocess.run(["docker", *args], check=True, text=True, **kwargs)


def check_http(base_url):
    opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def request(path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        return opener.open(Request(
            base_url + path, data=data, headers={"Content-Type": "application/json"},
        ), timeout=5)

    deadline = time.monotonic() + 60
    while True:
        try:
            with request("/healthz") as response:
                assert json.load(response)["status"] == "ok"
            break
        except (URLError, TimeoutError, ConnectionError):
            if time.monotonic() >= deadline:
                raise RuntimeError("Container did not become healthy within 60 seconds")
            time.sleep(1)

    with request("/") as response:
        assert "text/html" in response.headers["Content-Type"]
        html = response.read().decode()
        assert 'id="root"' in html, "React entry point is missing"
    assets = re.findall(r'(?:src|href)="(/assets/[^"\s]+)"', html)
    assert assets, "Built frontend assets are missing"
    for asset in assets:
        with request(asset) as response:
            assert "text/html" not in response.headers["Content-Type"], f"SPA fallback served for {asset}"
            assert response.read(), f"Empty frontend asset: {asset}"

    for path, expected_status in [("/api/languages", 401), ("/api/nonexistent", 404)]:
        try:
            with request(path):
                raise AssertionError(f"Expected HTTP {expected_status} from {path}")
        except HTTPError as error:
            assert error.code == expected_status

    for password in ("wrong-password", "change-me"):
        try:
            with request("/api/auth/login", {"username": "smoke-user", "password": password}):
                raise AssertionError("Incorrect/default plaintext password was accepted")
        except HTTPError as error:
            assert error.code == 401

    with request("/api/auth/login", {"username": "smoke-user", "password": "smoke-password"}) as response:
        assert json.load(response)["username"] == "smoke-user"
        assert "HttpOnly" in response.headers["Set-Cookie"]
    with request("/api/languages") as response:
        assert "ko" in json.load(response)["languages"]
    with request("/api/auth/logout", {}) as response:
        assert json.load(response)["ok"]
    with request("/api/auth/me") as response:
        assert json.load(response) == {"authenticated": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    image = parser.parse_args().image
    # Generate a test-only hash inside the image so this host script stays
    # stdlib-only and exercises the exact Argon2 implementation being shipped.
    password_hash = docker(
        "run", "--rm", "--network", "none", image, "python", "-c",
        "from app.passwords import hash_password; print(hash_password('smoke-password'))",
        capture_output=True,
    ).stdout.strip()
    container = "ytmd-smoke-" + uuid.uuid4().hex[:12]
    try:
        docker(
            "run", "--detach", "--name", container,
            "--publish", "127.0.0.1::8000",
            "--env", "APP_USERNAME=smoke-user",
            "--env", "APP_PASSWORD_HASH=" + password_hash,
            "--env", "SECRET_KEY=smoke-test-key-at-least-32-bytes-long",
            "--env", "COOKIE_SECURE=false", image,
            stdout=subprocess.DEVNULL,
        )
        address = docker("port", container, "8000/tcp", capture_output=True).stdout.strip()
        check_http("http://" + address)
        docker("exec", container, "ffmpeg", "-version", stdout=subprocess.DEVNULL)
        print("Container smoke test passed: health, SPA assets, Argon2id auth, API routing and ffmpeg.")
    except Exception:
        subprocess.run(["docker", "logs", container], check=False)
        raise
    finally:
        subprocess.run(["docker", "rm", "--force", container], check=False, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
