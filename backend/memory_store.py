"""
In-memory stand-in for a MongoDB collection (mongomock behind a small async
adapter). Used when MongoDB is not configured or not reachable, so the app
still runs. Data is lost on every restart.
"""
import mongomock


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


class AsyncMemoryCollection:
    """Just enough of PyMongo's async collection API for db.py."""

    def __init__(self, collection=None):
        self._c = collection if collection is not None else (
            mongomock.MongoClient(tz_aware=True)["void_forge"]["creatures"]
        )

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
