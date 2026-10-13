import os
from tempfile import TemporaryDirectory

import pytest
from fastapi.testclient import TestClient

from app.passwords import hash_password


# Configure the app before importing it: tests must never use real credentials
# or create jobs in the developer's configured data directory.
_data_dir = TemporaryDirectory(prefix="ytmd-tests-")
os.environ.update(
    APP_USERNAME="test-user",
    APP_PASSWORD_HASH=hash_password("test-password"),
    APP_PASSWORD="legacy-test-password",
    SECRET_KEY="test-signing-key-that-is-at-least-32-bytes-long",
    TOKEN_TTL_HOURS="1",
    COOKIE_SECURE="false",
    MAX_CONCURRENT_DOWNLOADS="2",
    JOB_TTL_MINUTES="60",
    DATA_DIR=_data_dir.name,
    CORS_ORIGINS="[]",
)


@pytest.fixture(scope="session", autouse=True)
def test_data_directory():
    yield
    _data_dir.cleanup()


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def authenticated_client(client):
    response = client.post(
        "/api/auth/login",
        json={"username": "test-user", "password": "test-password"},
    )
    assert response.status_code == 200
    return client


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    from app.jobs import JobManager
    from app.routes import download

    manager = JobManager(str(tmp_path / "jobs"), ttl_minutes=1)
    monkeypatch.setattr(download, "job_manager", manager)
    return manager
