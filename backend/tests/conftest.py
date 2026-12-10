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
os.environ.pop("RENDER_EXTERNAL_URL", None)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402


class _AsyncCursor:
    def __init__(self, cursor):
        self._cursor = cursor

    def sort(self, *a, **kw):
        self._cursor = self._cursor.sort(*a, **kw)
        return self

    def skip(self, n):
        self._cursor = self._cursor.skip(n)
        return self

    def limit(self, n):
        self._cursor = self._cursor.limit(n)
        return self

    def __aiter__(self):
        self._it = iter(self._cursor)
        return self

    async def __anext__(self):
        try:
            return next(self._it)
        except StopIteration:
            raise StopAsyncIteration


class AsyncMongomockCollection:
    """Just enough of PyMongo's async collection API for db.py."""

    def __init__(self, collection):
        self._c = collection

    def find(self, *a, **kw):
        return _AsyncCursor(self._c.find(*a, **kw))

    async def insert_one(self, *a, **kw):
        return self._c.insert_one(*a, **kw)

    async def find_one(self, *a, **kw):
        return self._c.find_one(*a, **kw)

    async def delete_one(self, *a, **kw):
        return self._c.delete_one(*a, **kw)

    async def count_documents(self, *a, **kw):
        return self._c.count_documents(*a, **kw)

    async def create_index(self, *a, **kw):
        return self._c.create_index(*a, **kw)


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
        db.set_collection(AsyncMongomockCollection(coll))
        # Keep init_db/close_db from opening (or dropping) a real connection.
        monkeypatch.setattr(db, "close_db", _noop)
        yield
        db.set_collection(None)


async def _noop():
    return None
