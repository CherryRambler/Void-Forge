from datetime import timezone

from db import Creature


def _creature_to_response(c: Creature) -> dict:
    created = c.created_at
    if created is not None and created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)  # stored as naive UTC

    return {
        "creature_id": c.creature_id,
        "title":       c.title,
        "subtitle":    c.subtitle or "",
        "backstory":   c.backstory or "",
        "weakness":    c.weakness or "",
        "ability":     c.ability or "",
        "rarity":      c.rarity,
        "stats": {
            "intensity":     c.intensity,
            "stealth":       c.stealth,
            "rift_affinity": c.rift_affinity,
        },
        "prompt":     c.prompt or "",
        "created_at": created,
        "thumb_url":  f"/images/{c.creature_id}/thumb",
        "full_url":   f"/images/{c.creature_id}/full",
    }
