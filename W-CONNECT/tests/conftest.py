import os
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_tmp = tempfile.mkdtemp(prefix="wconnect_test_")
os.environ.update(
    APP_MODE="demo", DATA_DIR=_tmp, DATABASE_URL="sqlite:///" + str(Path(_tmp) / "test.db").replace("\\", "/"),
    DEMO_PASSWORD="Test-only-pass-2026!", ALLOW_ORGANIZATION_SHARE="true", RATE_LIMIT_PER_MINUTE="100000",
    LOGIN_RATE_PER_MINUTE="100000", LLM_INTERNAL_URL="", OCR_INTERNAL_URL="",
)
PW = "Test-only-pass-2026!"
H = {"X-WC-Request": "1"}


@pytest.fixture(scope="session")
def app():
    from fastapi.testclient import TestClient
    from app.main import app as fastapi_app
    with TestClient(fastapi_app):  # lifespan: 스키마 생성 + 데모 시드
        yield fastapi_app


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient

    def make(username=None, password=PW):
        c = TestClient(app, headers=H)
        if username:
            r = c.post("/api/auth/login", json={"username": username, "password": password})
            assert r.status_code == 200, r.text
        return c
    return make


@pytest.fixture
def sample():
    def read(name):
        return (ROOT / "samples" / "cards" / name).read_bytes()
    return read
