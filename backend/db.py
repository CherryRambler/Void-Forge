"""
MongoDB storage (PyMongo's native async API).

Configure with:
    MONGODB_URI=mongodb+srv://USER:PASSWORD@cluster0.xxxxx.mongodb.net/
    MONGODB_DB=void_forge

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

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
MONGODB_DB  = os.getenv("MONGODB_DB", "void_forge")

IMAGE_FIELDS = ("full_image", "thumb_image")
_NO_IMAGES   = {field: 0 for field in IMAGE_FIELDS}

_client: Optional[AsyncMongoClient] = None
_collection = None


def get_collection():
    if _collection is None:
        raise RuntimeError("Database not initialised — call init_db() first.")
    return _collection


def set_collection(collection) -> None:
    """Swap in another collection (used by the tests)."""
    global _collection
    _collection = collection


async def init_db() -> None:
    """Connect, verify the connection, and make sure indexes exist."""
    global _client

    if _collection is None:
        options = {
            "tz_aware": True,                    # datetimes come back as UTC-aware
            "serverSelectionTimeoutMS": 10_000,  # fail fast if Atlas is unreachable
        }
        if MONGODB_URI.startswith("mongodb+srv://"):
            options["tlsCAFile"] = certifi.where()  # avoids missing-CA errors on some hosts

        _client = AsyncMongoClient(MONGODB_URI, **options)
        await _client.admin.command("ping")
        set_collection(_client[MONGODB_DB]["creatures"])

    await get_collection().create_index([("created_at", DESCENDING)])


async def close_db() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None
    set_collection(None)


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
