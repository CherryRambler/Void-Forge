import asyncio
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import db
import generation
import main


def _png() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (64, 64), (200, 0, 0)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def client(monkeypatch):
    async def fake_image(prompt):
        return _png()

    async def fake_lore(prompt):
        return {"title": "Test Beast", "subtitle": "Of Tests", "backstory": "b",
                "weakness": "w", "ability": "a", "rarity": "Rare",
                "stats": {"intensity": 10, "stealth": 20, "rift_affinity": 30}}

    monkeypatch.setattr(generation, "generate_image_huggingface", fake_image)
    monkeypatch.setattr(generation, "generate_lore_openrouter", fake_lore)

    async def reset():
        async with db.engine.begin() as conn:
            await conn.run_sync(db.Base.metadata.drop_all)
        await db.engine.dispose()

    asyncio.run(reset())
    with TestClient(main.app) as c:
        yield c


def test_generate_persists_and_serves_images(client):
    r = client.post("/generate", json={"prompt": "a shadow beast from the rift"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["title"] == "Test Beast"
    assert body["stats"] == {"intensity": 10, "stealth": 20, "rift_affinity": 30}
    assert body["thumb_url"] == f"/images/{body['creature_id']}/thumb"
    assert body["created_at"].endswith(("Z", "+00:00"))

    got = client.get(f"/creatures/{body['creature_id']}")
    assert got.status_code == 200 and got.json()["title"] == "Test Beast"

    for kind, size in (("full", 1024), ("thumb", 512)):
        img = client.get(f"/images/{body['creature_id']}/{kind}")
        assert img.status_code == 200
        assert img.headers["content-type"] == "image/png"
        assert "immutable" in img.headers["cache-control"]
        assert Image.open(BytesIO(img.content)).size == (size, size)


def test_list_is_newest_first(client):
    ids = [client.post("/generate", json={"prompt": f"creature number {i}"}).json()["creature_id"]
           for i in range(3)]
    r = client.get("/creatures", params={"limit": 2})
    data = r.json()
    assert data["total"] == 3
    assert [c["creature_id"] for c in data["creatures"]] == ids[::-1][:2]
    assert client.get("/creatures", params={"limit": 2, "skip": 2}).json()["creatures"][0]["creature_id"] == ids[0]


def test_malformed_llm_lore_does_not_break_gallery(client, monkeypatch):
    async def bad_lore(prompt):
        return {"title": None, "rarity": "Mythic legendary!!",
                "stats": {"intensity": "high", "stealth": 150, "rift_affinity": "-7"}}

    monkeypatch.setattr(generation, "generate_lore_openrouter", bad_lore)
    r = client.post("/generate", json={"prompt": "a broken scribe output"})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["rarity"] == "Legendary"
    assert c["stats"]["stealth"] == 100 and c["stats"]["rift_affinity"] == 0
    assert 0 <= c["stats"]["intensity"] <= 100
    assert c["title"]  # filled from fallback

    assert client.get("/creatures").status_code == 200


@pytest.mark.parametrize("prompt", ["hey", "     ", "x" * 201])
def test_prompt_validation(client, prompt):
    assert client.post("/generate", json={"prompt": prompt}).status_code == 422


def test_delete_requires_admin_key(client):
    cid = client.post("/generate", json={"prompt": "doomed creature"}).json()["creature_id"]
    assert client.delete(f"/creatures/{cid}").status_code == 401
    assert client.delete(f"/creatures/{cid}", headers={"X-Admin-Key": "wrong"}).status_code == 401
    assert client.delete(f"/creatures/{cid}", headers={"X-Admin-Key": "test-admin-key"}).status_code == 200
    assert client.get(f"/creatures/{cid}").status_code == 404
    assert client.get(f"/images/{cid}/thumb").status_code == 404


def test_missing_creature_404(client):
    assert client.get("/creatures/nope").status_code == 404
    assert client.get("/images/nope/full").status_code == 404
