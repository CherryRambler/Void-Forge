from datetime import timezone


def _creature_to_response(doc: dict) -> dict:
    created = doc.get("created_at")
    if created is not None and created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)  # stored as UTC

    creature_id = doc["_id"]
    stats = doc.get("stats") or {}

    return {
        "creature_id": creature_id,
        "title":       doc.get("title") or "Unknown Entity",
        "subtitle":    doc.get("subtitle") or "",
        "backstory":   doc.get("backstory") or "",
        "weakness":    doc.get("weakness") or "",
        "ability":     doc.get("ability") or "",
        "rarity":      doc.get("rarity") or "Common",
        "stats": {
            "intensity":     stats.get("intensity", 50),
            "stealth":       stats.get("stealth", 50),
            "rift_affinity": stats.get("rift_affinity", 50),
        },
        "prompt":     doc.get("prompt") or "",
        "created_at": created,
        "thumb_url":  f"/images/{creature_id}/thumb",
        "full_url":   f"/images/{creature_id}/full",
    }
