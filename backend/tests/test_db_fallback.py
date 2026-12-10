import asyncio

import db


def _fresh_init(monkeypatch, uri):
    monkeypatch.setattr(db, "MONGODB_URI", uri)
    db.set_collection(None)
    db._status.update(backend=None, error=None)
    try:
        asyncio.run(db.init_db())
        return db.status()
    finally:
        db.set_collection(None)
        db._status.update(backend=None, error=None)


def test_no_uri_falls_back_to_memory(monkeypatch):
    st = _fresh_init(monkeypatch, "")
    assert st["backend"] == "memory"
    assert "MONGODB_URI is not set" in st["error"]


def test_unreachable_mongodb_falls_back_to_memory(monkeypatch):
    # Port 1 refuses connections; shorten the wait for the test.
    st = _fresh_init(monkeypatch, "mongodb://127.0.0.1:1/?serverSelectionTimeoutMS=500")
    assert st["backend"] == "memory"
    assert "Could not connect to MongoDB" in st["error"]


def test_health_reports_database_and_commit(monkeypatch):
    from tests.test_api import client  # noqa: F401
    from fastapi.testclient import TestClient
    import main

    monkeypatch.setenv("RENDER_GIT_COMMIT", "abcdef1234567890")
    with TestClient(main.app) as c:
        body = c.get("/health").json()
    assert body["commit"] == "abcdef1"
    assert body["database"]["backend"] in ("memory", "mongodb", "custom")
