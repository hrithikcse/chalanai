import io
import secrets

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import security
from app.config import get_settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    """Fresh settings, database and upload folder for every test; never reads the real .env."""
    from app import config

    monkeypatch.setitem(config.Settings.model_config, "env_file", None)
    for name in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ACCESS_CODE", "MOCK_MODE", "AI_PROVIDER", "GEMINI_MODEL", "GEMINI_CHECK_MODEL", "DOUBLE_CHECK", "CONFIRM_BENGALI"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    get_settings.cache_clear()
    security.upload_limiter._hits.clear()
    yield get_settings()
    get_settings.cache_clear()


@pytest.fixture
def client(settings):
    from app.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        c.headers["X-Workspace-Key"] = secrets.token_urlsafe(32)
        yield c


@pytest.fixture
def png():
    def make(color=(255, 255, 255), size=(60, 60)) -> bytes:
        buffer = io.BytesIO()
        Image.new("RGB", size, color).save(buffer, "PNG")
        return buffer.getvalue()

    return make
