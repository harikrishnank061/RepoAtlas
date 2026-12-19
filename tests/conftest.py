import pytest
from fastapi.testclient import TestClient

from app import database as storage
from app import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB", tmp_path / "test.db")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    storage.init_db()
    with TestClient(main.app) as c:
        yield c
