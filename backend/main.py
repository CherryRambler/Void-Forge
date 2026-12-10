import asyncio
import os
import secrets
import traceback
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional

import httpx
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

import db
from generation import generate_creature
from models import CreatureListResponse, CreatureResponse, GenerateRequest
from utils import _creature_to_response

ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "")

DEFAULT_ORIGINS = "http://localhost:5173,https://void-forge-zeta.vercel.app"
CORS_ORIGINS = [
    o.strip() for o in os.getenv("CORS_ORIGINS", DEFAULT_ORIGINS).split(",") if o.strip()
]


# ---------------------------------------------------------------------------
# KEEP-ALIVE — prevents Render free tier from sleeping
# ---------------------------------------------------------------------------

async def keep_alive(base_url: str):
    """Pings /health every 14 minutes so Render never spins down."""
    await asyncio.sleep(60)  # wait 1 min after startup before first ping
    while True:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.get(f"{base_url}/health")
                print("Keep-alive ping sent.")
        except Exception as e:
            print(f"Keep-alive ping failed: {e}")
        await asyncio.sleep(840)  # 14 minutes


# ---------------------------------------------------------------------------
# LIFESPAN — runs on startup/shutdown
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.init_db()

    # Render sets RENDER_EXTERNAL_URL; locally there is nothing to keep awake.
    ping_task = None
    render_url = os.getenv("RENDER_EXTERNAL_URL")
    if render_url:
        ping_task = asyncio.create_task(keep_alive(render_url.rstrip("/")))

    yield

    if ping_task:
        ping_task.cancel()
    await db.close_db()


# ---------------------------------------------------------------------------
# APP
# ---------------------------------------------------------------------------

app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# GENERATE CREATURE
# ---------------------------------------------------------------------------
@app.post("/generate", response_model=CreatureResponse)
async def generate(request: GenerateRequest):
    # GenerateRequest already strips and enforces 5-200 characters.
    prompt = request.prompt

    try:
        result = await asyncio.wait_for(generate_creature(prompt), timeout=75)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="Generation timed out.")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Generation failed: {e}")

    lore   = result["lore"]  # already normalized by generation.normalize_lore
    images = result["images"]

    if not images.get("full") or not images.get("thumb"):
        raise HTTPException(status_code=500, detail="Image generation produced no output.")

    doc = {
        "_id":        str(uuid.uuid4()),
        "title":      lore["title"],
        "subtitle":   lore["subtitle"],
        "backstory":  lore["backstory"],
        "weakness":   lore["weakness"],
        "ability":    lore["ability"],
        "rarity":     lore["rarity"],
        "stats":      lore["stats"],
        "prompt":     prompt,
        "created_at": datetime.now(timezone.utc),
        "full_image":  images["full"],
        "thumb_image": images["thumb"],
    }

    try:
        await db.insert_creature(doc)
    except Exception:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="Database insert failed.")

    response = _creature_to_response(doc)
    # Tell the user why they got a placeholder instead of their creature's image.
    response["image_warning"] = result.get("image_error")
    return response


# ---------------------------------------------------------------------------
# GET ALL CREATURES (newest first)
# ---------------------------------------------------------------------------
@app.get("/creatures", response_model=CreatureListResponse)
async def get_creatures(
    limit: int = Query(default=10, ge=1, le=100),
    skip:  int = Query(default=0,  ge=0),
):
    try:
        rows, total = await db.list_creatures(limit=limit, skip=skip)
    except Exception:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="Failed to fetch creatures.")

    return {"total": total, "creatures": [_creature_to_response(c) for c in rows]}


# ---------------------------------------------------------------------------
# GET SINGLE CREATURE
# ---------------------------------------------------------------------------
@app.get("/creatures/{creature_id}", response_model=CreatureResponse)
async def get_creature(creature_id: str):
    try:
        creature = await db.get_creature(creature_id)
    except Exception:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="Database query failed.")

    if not creature:
        raise HTTPException(status_code=404, detail=f"Creature '{creature_id}' not found.")

    return _creature_to_response(creature)


# ---------------------------------------------------------------------------
# SERVE IMAGES
# ---------------------------------------------------------------------------
def _image_media_type(data: bytes) -> str:
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:2] == b"\xff\xd8":
        return "image/jpeg"
    return "image/png"


async def _serve_image(creature_id: str, kind: str) -> Response:
    try:
        data = await db.get_image(creature_id, kind)
    except Exception:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="Database query failed.")

    if not data:
        raise HTTPException(status_code=404, detail="Image not found.")

    return Response(
        content=data,
        media_type=_image_media_type(data),
        # A creature's image never changes, so browsers/CDNs can keep it forever.
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@app.get("/images/{creature_id}/full")
async def get_image_full(creature_id: str):
    return await _serve_image(creature_id, "full")


@app.get("/images/{creature_id}/thumb")
async def get_image_thumb(creature_id: str):
    return await _serve_image(creature_id, "thumb")


# ---------------------------------------------------------------------------
# DELETE CREATURE (admin only)
# ---------------------------------------------------------------------------
@app.delete("/creatures/{creature_id}")
async def delete_creature(creature_id: str, x_admin_key: Optional[str] = Header(default=None)):
    if not ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Deleting creatures is disabled.")
    if not x_admin_key or not secrets.compare_digest(x_admin_key, ADMIN_API_KEY):
        raise HTTPException(status_code=401, detail="Invalid admin key.")

    try:
        deleted = await db.delete_creature(creature_id)
    except Exception:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="Database delete failed.")

    if not deleted:
        raise HTTPException(status_code=404, detail=f"Creature '{creature_id}' not found.")

    return {"message": f"Creature '{creature_id}' deleted successfully."}


# ---------------------------------------------------------------------------
# HEALTH CHECK
# ---------------------------------------------------------------------------
@app.get("/health")
async def health():
    return {
        "status": "ok",
        "database": db.status(),
        # Render sets RENDER_GIT_COMMIT: shows which commit is actually live.
        "commit": (os.getenv("RENDER_GIT_COMMIT") or "")[:7] or None,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
