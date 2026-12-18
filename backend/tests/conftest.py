import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import init_db
from app.main import app


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_dev.db"
    monkeypatch.setattr(settings, "sqlite_path", str(db_file))
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "voice_provider_mode", "mock")
    monkeypatch.setattr(settings, "elevenlabs_api_key", "")
    init_db()
    return db_file


@pytest.fixture()
def client(isolated_db):
    with TestClient(app) as c:
        yield c
