"""
MongoDB storage (PyMongo's native async API).

Configure with:
    MONGODB_URI=mongodb+srv://USER:PASSWORD@cluster0.xxxxx.mongodb.net/
    MONGODB_DB=void_forge

If MONGODB_URI is not set, or MongoDB can't be reached at startup, the app
falls back to temporary in-memory storage (see memory_store.py) instead of
refusing to start; /health reports which one is in use.

Each creature is one document whose _id is the creature_id. Image bytes are
stored in the same document (BSON binary) and are only loaded by the
image endpoints; list/detail queries exclude them with a projection.
"""
import os
from typing import Optional

import certifi
from dotenv import load_dotenv
from pymongo import AsyncMongoClient, DESCENDING

load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI", "").strip()
MONGODB_DB  = os.getenv("MONGODB_DB", "void_forge")

IMAGE_FIELDS = ("full_image", "thumb_image")
_NO_IMAGES   = {field: 0 for field in IMAGE_FIELDS}

_client: Optional[AsyncMongoClient] = None
_collection = None
_status = {"backend": None, "error": None}


def status() -> dict:
    """Which storage is in use: {"backend": "mongodb" | "memory", "error": ...}."""
    return dict(_status)


def get_collection():
    if _collection is None:
        raise RuntimeError("Database not initialised — call init_db() first.")
    return _collection


def set_collection(collection) -> None:
    """Swap in another collection (used by the tests)."""
    global _collection
    _collection = collection


async def _connect_mongodb() -> None:
    global _client
    options = {
        "tz_aware": True,                    # datetimes come back as UTC-aware
        "serverSelectionTimeoutMS": 10_000,  # fail fast if Atlas is unreachable
    }
    if MONGODB_URI.startswith("mongodb+srv://"):
        options["tlsCAFile"] = certifi.where()  # avoids missing-CA errors on some hosts

    _client = AsyncMongoClient(MONGODB_URI, **options)
    try:
        await _client.admin.command("ping")
    except Exception:
        await _client.close()
        _client = None
        raise
    set_collection(_client[MONGODB_DB]["creatures"])


def _use_memory(reason: str) -> None:
    from memory_store import AsyncMemoryCollection

    print("=" * 70)
    print(f"WARNING: {reason}")
    print("Using TEMPORARY in-memory storage: creatures are lost on restart.")
    print("=" * 70)
    set_collection(AsyncMemoryCollection())
    _status.update(backend="memory", error=reason)


async def init_db() -> None:
    """Connect to MongoDB (or fall back to memory) and ensure indexes exist."""
    if _collection is None:
        if not MONGODB_URI:
            _use_memory("MONGODB_URI is not set.")
        else:
            try:
                await _connect_mongodb()
                _status.update(backend="mongodb", error=None)
                print(f"Connected to MongoDB (database '{MONGODB_DB}').")
            except Exception as e:
                first_line = (str(e).splitlines() or [type(e).__name__])[0][:300]
                _use_memory(f"Could not connect to MongoDB: {type(e).__name__}: {first_line}")
    elif _status["backend"] is None:
        _status.update(backend="custom", error=None)  # set by tests

    await get_collection().create_index([("created_at", DESCENDING)])


async def close_db() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None
    set_collection(None)
    _status.update(backend=None, error=None)


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------

async def insert_creature(doc: dict) -> None:
    await get_collection().insert_one(doc)


async def list_creatures(limit: int, skip: int) -> tuple[list[dict], int]:
    """Newest first, without image bytes."""
    coll = get_collection()
    cursor = (
        coll.find({}, _NO_IMAGES)
        .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
        .skip(skip)
        .limit(limit)
    )
    docs  = [doc async for doc in cursor]
    total = await coll.count_documents({})
    return docs, total


async def get_creature(creature_id: str) -> Optional[dict]:
    return await get_collection().find_one({"_id": creature_id}, _NO_IMAGES)


async def get_image(creature_id: str, kind: str) -> Optional[bytes]:
    field = "full_image" if kind == "full" else "thumb_image"
    doc = await get_collection().find_one({"_id": creature_id}, {field: 1})
    return bytes(doc[field]) if doc and doc.get(field) else None


async def delete_creature(creature_id: str) -> bool:
    result = await get_collection().delete_one({"_id": creature_id})
    return result.deleted_count > 0
