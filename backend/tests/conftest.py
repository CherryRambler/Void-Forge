"""
Tests run against a real MongoDB when TEST_MONGODB_URI is set, e.g.
    TEST_MONGODB_URI=mongodb://localhost:27017 pytest
Otherwise they use mongomock (in-memory) through a small async adapter.
The test database is wiped before every test — never point it at real data.
"""
import os
import sys
from pathlib import Path

import pytest

TEST_MONGODB_URI = os.getenv("TEST_MONGODB_URI")
os.environ["MONGODB_URI"] = TEST_MONGODB_URI or "mongodb://localhost:27017"
os.environ["MONGODB_DB"] = "void_forge_test"
os.environ["ADMIN_API_KEY"] = "test-admin-key"
os.environ["IMAGE_PROVIDERS"] = "huggingface"  # no real network calls in tests
os.environ.pop("CLOUDFLARE_ACCOUNT_ID", None)
os.environ.pop("CLOUDFLARE_API_TOKEN", None)
os.environ.pop("RENDER_EXTERNAL_URL", None)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402
from memory_store import AsyncMemoryCollection  # noqa: E402


@pytest.fixture
def use_test_db(monkeypatch):
    if TEST_MONGODB_URI:
        # Real server: db.init_db() connects; wipe the collection first.
        import pymongo
        pymongo.MongoClient(TEST_MONGODB_URI)["void_forge_test"]["creatures"].drop()
        yield
    else:
        import mongomock
        coll = mongomock.MongoClient(tz_aware=True)["void_forge_test"]["creatures"]
        db.set_collection(AsyncMemoryCollection(coll))
        # Keep init_db/close_db from opening (or dropping) a real connection.
        monkeypatch.setattr(db, "close_db", _noop)
        yield
        db.set_collection(None)


async def _noop():
    return None
