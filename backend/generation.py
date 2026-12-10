import asyncio
import base64
import json
import os
import re
import random
from io import BytesIO

from typing import Optional
from urllib.parse import quote

import httpx

from dotenv import load_dotenv
from openai import AsyncOpenAI

from image_utils import process_creature_images

# ---------------------------------------------------------------------------
# LOAD ENV
# ---------------------------------------------------------------------------

load_dotenv()

HF_API_KEY         = os.getenv("HF_API_KEY")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

# ---------------------------------------------------------------------------
# OPENROUTER CLIENT
# ---------------------------------------------------------------------------

openrouter_client = AsyncOpenAI(
    api_key=OPENROUTER_API_KEY,
    base_url="https://openrouter.ai/api/v1",
) if OPENROUTER_API_KEY else None

RARITY_TIERS = ["Common", "Rare", "Epic", "Legendary"]


# ---------------------------------------------------------------------------
# IMAGE GENERATION — Hugging Face Inference Providers
# ---------------------------------------------------------------------------

# The model and provider can be changed without touching code.
# provider="auto" lets Hugging Face route to whichever provider currently
# serves the model (hf-inference, fal-ai, replicate, ...), so the app keeps
# working when a model moves between providers.
HF_IMAGE_MODEL = os.getenv("HF_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell")
HF_PROVIDER    = os.getenv("HF_PROVIDER", "auto")
HF_TIMEOUT     = 40.0

IMAGE_STYLE_PREFIX = (
    "pixel art sprite, 16-bit, retro game, sharp edges, no blur, "
    "dark fantasy creature, glowing eyes, black background, centered, "
)


class ImageGenerationError(Exception):
    """Image generation failed; the message is safe to show to users."""


def _describe_hf_error(e: Exception) -> str:
    status = getattr(getattr(e, "response", None), "status_code", None)
    if status == 401:
        return "Hugging Face rejected the API key (401). Check HF_API_KEY."
    if status == 402:
        return "Hugging Face free credits are used up for this month (402)."
    if status == 403:
        return ("Hugging Face API key lacks permission (403). Create a token with "
                "'Make calls to Inference Providers' enabled.")
    if status == 404:
        return f"Model {HF_IMAGE_MODEL} is not available from provider '{HF_PROVIDER}' (404)."
    if status == 429:
        return "Hugging Face rate limit reached (429). Try again in a minute."
    if status == 503:
        return "Image model is loading or overloaded (503). Try again shortly."
    text = str(e).splitlines()[0] if str(e) else type(e).__name__
    return f"Hugging Face error{f' ({status})' if status else ''}: {text[:200]}"


def _text_to_image_sync(prompt: str) -> bytes:
    from huggingface_hub import InferenceClient  # imported lazily: heavy module

    client = InferenceClient(provider=HF_PROVIDER, api_key=HF_API_KEY, timeout=HF_TIMEOUT)
    image = client.text_to_image(
        IMAGE_STYLE_PREFIX + prompt,
        model=HF_IMAGE_MODEL,
        num_inference_steps=4,   # FLUX.1-schnell is distilled for 1-4 steps
    )
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


async def generate_image_huggingface(prompt: str) -> bytes:
    """Generate a creature image with FLUX.1-schnell via Hugging Face."""
    if not HF_API_KEY:
        raise ImageGenerationError("HF_API_KEY is not set on the server.")
    try:
        # huggingface_hub's client is synchronous; run it off the event loop.
        return await asyncio.to_thread(_text_to_image_sync, prompt)
    except ImageGenerationError:
        raise
    except Exception as e:
        raise ImageGenerationError(_describe_hf_error(e)) from e


# ---------------------------------------------------------------------------
# IMAGE GENERATION — Cloudflare Workers AI (free daily allowance)
# ---------------------------------------------------------------------------

CF_ACCOUNT_ID  = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
CF_API_TOKEN   = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
CF_IMAGE_MODEL = os.getenv("CLOUDFLARE_IMAGE_MODEL", "@cf/black-forest-labs/flux-1-schnell")


async def generate_image_cloudflare(prompt: str) -> bytes:
    """FLUX.1-schnell on Cloudflare Workers AI (returns JPEG bytes)."""
    if not (CF_ACCOUNT_ID and CF_API_TOKEN):
        raise ImageGenerationError("Cloudflare is not configured.")

    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/{CF_IMAGE_MODEL}"
    async with httpx.AsyncClient(timeout=40.0) as client:
        r = await client.post(
            url,
            headers={"Authorization": f"Bearer {CF_API_TOKEN}"},
            json={"prompt": IMAGE_STYLE_PREFIX + prompt, "steps": 4},
        )
    if r.status_code in (401, 403):
        raise ImageGenerationError(f"Cloudflare rejected the API token ({r.status_code}).")
    if r.status_code == 429:
        raise ImageGenerationError("Cloudflare free daily allowance is used up (429).")
    if r.status_code != 200:
        raise ImageGenerationError(f"Cloudflare error ({r.status_code}): {r.text[:200]}")

    b64 = (r.json().get("result") or {}).get("image")
    if not b64:
        raise ImageGenerationError("Cloudflare returned no image.")
    return base64.b64decode(b64)


# ---------------------------------------------------------------------------
# IMAGE GENERATION — Pollinations.ai (free, no account or key)
# ---------------------------------------------------------------------------
# Anonymous requests are rate limited and get a small "pollinations.ai" logo.

POLLINATIONS_URL = "https://image.pollinations.ai/prompt/"


async def generate_image_pollinations(prompt: str) -> bytes:
    params = {
        "width": 1024, "height": 1024, "model": "flux",
        "nologo": "true", "seed": random.randint(1, 2**31 - 1),
    }
    url = POLLINATIONS_URL + quote(IMAGE_STYLE_PREFIX + prompt, safe="")
    async with httpx.AsyncClient(timeout=45.0, follow_redirects=True) as client:
        r = await client.get(url, params=params)
    if r.status_code == 429:
        raise ImageGenerationError("Pollinations rate limit reached (429). Try again in a minute.")
    if r.status_code != 200:
        raise ImageGenerationError(f"Pollinations error ({r.status_code}).")
    if not r.headers.get("content-type", "").startswith("image/"):
        raise ImageGenerationError("Pollinations did not return an image.")
    return r.content


# ---------------------------------------------------------------------------
# IMAGE PROVIDER CHAIN
# ---------------------------------------------------------------------------
# Providers are tried in order until one returns an image. Override with e.g.
#   IMAGE_PROVIDERS=cloudflare,huggingface,pollinations
# Cloudflare is skipped automatically when it isn't configured.

_IMAGE_PROVIDERS = {
    "cloudflare":   ("Cloudflare",   lambda p: generate_image_cloudflare(p)),
    "huggingface":  ("Hugging Face", lambda p: generate_image_huggingface(p)),
    "pollinations": ("Pollinations", lambda p: generate_image_pollinations(p)),
}
IMAGE_TIME_BUDGET = 80.0   # seconds for all providers together


def _image_provider_order() -> list[str]:
    names = os.getenv("IMAGE_PROVIDERS", "cloudflare,huggingface,pollinations")
    order = [n.strip().lower() for n in names.split(",") if n.strip().lower() in _IMAGE_PROVIDERS]
    if not (CF_ACCOUNT_ID and CF_API_TOKEN):
        order = [n for n in order if n != "cloudflare"]
    return order


async def generate_image(prompt: str) -> tuple[bytes, str]:
    """Try each provider in turn. Returns (image_bytes, provider_label)."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + IMAGE_TIME_BUDGET
    errors = []

    for name in _image_provider_order():
        label, fn = _IMAGE_PROVIDERS[name]
        remaining = deadline - loop.time()
        if remaining < 5:
            errors.append(f"{label}: skipped (out of time)")
            continue
        try:
            print(f"  Trying image provider: {label}")
            data = await asyncio.wait_for(fn(prompt), timeout=remaining)
            if not data:
                raise ImageGenerationError("empty response")
            return data, label
        except asyncio.TimeoutError:
            errors.append(f"{label}: timed out")
        except ImageGenerationError as e:
            errors.append(f"{label}: {e}")
        except Exception as e:
            errors.append(f"{label}: {_describe_hf_error(e) if name == 'huggingface' else type(e).__name__}")
        print(f"  {errors[-1]}")

    raise ImageGenerationError(" | ".join(errors) or "No image providers are enabled.")


# ---------------------------------------------------------------------------
# FALLBACK IMAGE — a valid placeholder shown when generation fails
# ---------------------------------------------------------------------------

# 12x12 pixel-art question mark
_PLACEHOLDER_GLYPH = [
    "....####....",
    "...######...",
    "..##....##..",
    "..##....##..",
    ".......##...",
    "......##....",
    ".....##.....",
    ".....##.....",
    "............",
    ".....##.....",
    ".....##.....",
    "............",
]


def generate_fallback_image() -> bytes:
    """Return a 1024x1024 PNG placeholder (dark background, red pixel '?')."""
    from PIL import Image

    size = 16
    img = Image.new("RGB", (size, size), (10, 0, 16))
    for y, row in enumerate(_PLACEHOLDER_GLYPH):
        for x, ch in enumerate(row):
            if ch == "#":
                img.putpixel((x + 2, y + 2), (153, 27, 27))
    img = img.resize((1024, 1024), Image.Resampling.NEAREST)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ---------------------------------------------------------------------------
# LORE GENERATION — OpenRouter
# ---------------------------------------------------------------------------

LORE_SYSTEM_PROMPT = """You are the Dark Scribe of the Shadow Realm.

Respond ONLY with valid JSON and nothing else. No markdown, no explanation, no backticks.

{
  "title": "",
  "subtitle": "",
  "backstory": "",
  "weakness": "",
  "ability": "",
  "rarity": "Common | Rare | Epic | Legendary",
  "stats": {
    "intensity": 0,
    "stealth": 0,
    "rift_affinity": 0
  }
}

Rules:
- stats values must be integers between 0 and 100
- rarity must be exactly one of: Common, Rare, Epic, Legendary
- All fields must be filled
"""

# ✅ :nitro suffix = OpenRouter routes to FASTEST available provider
# ✅ Models confirmed working and fast as of March 2026
OPENROUTER_MODELS = [
    "meta-llama/llama-3.3-70b-instruct:nitro",        # fastest routing, paid but very cheap
    "meta-llama/llama-3.3-70b-instruct:free",          # free fallback, same model
    "openrouter/free",                                  # auto-picks any working free model
    "stepfun-ai/step-3-5-flash:free",                  # fast MoE, only 11B active params
    "nvidia/llama-3.1-nemotron-nano-8b-instruct:free", # small = fast
]

# ✅ Per-model timeout — don't wait more than 10s on any single model
MODEL_TIMEOUT = 10.0


async def generate_lore_openrouter(prompt: str) -> dict:
    """
    Generate creature lore using OpenRouter.
    Uses :nitro for fastest routing, falls back through free models.
    Each model has a 10s timeout so slow models don't block.
    """
    if not openrouter_client:
        raise ValueError("OPENROUTER_API_KEY not set in .env")

    last_error = None

    for model in OPENROUTER_MODELS:
        try:
            print(f"  Trying model: {model}")

            # ✅ Per-model timeout — skip slow models fast
            response = await asyncio.wait_for(
                openrouter_client.chat.completions.create(
                    model=model,
                    temperature=0.8,
                    max_tokens=400,       # reduced from 600 — faster response
                    messages=[
                        {"role": "system", "content": LORE_SYSTEM_PROMPT},
                        {"role": "user",   "content": f"Generate lore for this creature: {prompt}"}
                    ],
                ),
                timeout=MODEL_TIMEOUT
            )

            text = response.choices[0].message.content.strip()

            # Strip accidental markdown fences
            text = re.sub(r"```(?:json)?", "", text).replace("```", "").strip()

            # Extract JSON even if surrounded by extra text
            match = re.search(r"\{.*\}", text, re.DOTALL)
            if not match:
                raise ValueError(f"No JSON found in response: {text[:200]}")

            result = json.loads(match.group())
            print(f"  Lore generated with: {model}")
            return result

        except asyncio.TimeoutError:
            print(f"  Model {model} timed out after {MODEL_TIMEOUT}s — skipping")
            last_error = TimeoutError(f"{model} timed out")
            continue

        except Exception as e:
            print(f"  Model {model} failed: {e}")
            last_error = e
            continue

    raise ValueError(f"All OpenRouter models failed. Last error: {last_error}")


# ---------------------------------------------------------------------------
# FALLBACK LORE — prompt-aware so each creature feels unique
# ---------------------------------------------------------------------------

def generate_fallback_lore(prompt: str) -> dict:
    """
    Returns unique lore based on prompt keywords.
    Each creature feels different even when all APIs fail.
    """
    words = prompt.lower().split()

    dark_words   = ["shadow", "dark", "void", "night", "black", "doom", "demon"]
    fire_words   = ["fire", "flame", "burn", "inferno", "blaze", "lava", "ember"]
    water_words  = ["water", "ocean", "sea", "tide", "wave", "aqua", "deep"]
    poison_words = ["poison", "venom", "toxic", "plague", "rot", "decay", "spore"]
    ice_words    = ["ice", "frost", "frozen", "cold", "snow", "blizzard", "glacial"]

    if any(w in words for w in dark_words):
        title    = "Shadow Wraith"
        subtitle = "Devourer of Light"
        ability  = "Umbral Strike — extinguishes all light in a 30ft radius"
        weakness = "Sunlight burns its form, forcing it to retreat"
    elif any(w in words for w in fire_words):
        title    = "Ember Fiend"
        subtitle = "Born of the Eternal Flame"
        ability  = "Inferno Breath — releases a cone of searing flame"
        weakness = "Water and ice rapidly cool its core, stunning it"
    elif any(w in words for w in water_words):
        title    = "Tide Leviathan"
        subtitle = "Lord of the Sunken Depths"
        ability  = "Abyssal Surge — summons a crushing wave of dark water"
        weakness = "Dry heat evaporates its liquid form"
    elif any(w in words for w in poison_words):
        title    = "Plague Stalker"
        subtitle = "Herald of Pestilence"
        ability  = "Toxic Miasma — releases a cloud of lethal spores"
        weakness = "Fire purifies its poisonous essence"
    elif any(w in words for w in ice_words):
        title    = "Glacial Specter"
        subtitle = "Child of the Eternal Winter"
        ability  = "Frost Nova — freezes all enemies within 20ft solid"
        weakness = "Intense heat melts its crystalline form instantly"
    else:
        titles     = ["Rift Crawler", "Chaos Specter", "Abyss Walker", "Void Sentinel", "Rune Fiend"]
        subtitles  = ["Born of Chaos", "From Beyond the Veil", "Servant of Entropy", "Fragment of Darkness", "Marked by the Rift"]
        abilities  = [
            "Rift Tear — opens a portal to drain enemy life force",
            "Chaos Bolt — fires unstable energy that warps reality",
            "Phase Shift — becomes intangible for 3 seconds",
            "Soul Drain — siphons the essence of nearby creatures",
            "Rune Burn — scorches enemies with ancient cursed glyphs",
        ]
        weaknesses = [
            "Holy light disrupts its chaotic energy",
            "Salt circles bind its movement",
            "Pure iron weakens its ethereal form",
            "Loud sound disrupts its concentration",
            "Silver reflects its curse back upon itself",
        ]
        idx      = random.randint(0, 4)
        title    = titles[idx]
        subtitle = subtitles[idx]
        ability  = abilities[idx]
        weakness = weaknesses[idx]

    backstories = [
        "Summoned from the deepest rift during the Age of Tears, this creature has haunted the realm ever since.",
        "Once a guardian spirit, corrupted beyond recognition by ancient dark magic.",
        "A fragment of a dead god, given terrible form by the despair of mortals.",
        "It does not hunt for sustenance — it hunts because destruction is its sole purpose.",
        "Forged in the space between worlds, it exists only to consume and expand the void.",
    ]

    return {
        "title":     title,
        "subtitle":  subtitle,
        "backstory": random.choice(backstories),
        "weakness":  weakness,
        "ability":   ability,
        "rarity":    random.choice(RARITY_TIERS),
        "stats": {
            "intensity":     random.randint(40, 100),
            "stealth":       random.randint(20, 100),
            "rift_affinity": random.randint(50, 100),
        }
    }


# ---------------------------------------------------------------------------
# MAIN PIPELINE
# ---------------------------------------------------------------------------

async def generate_creature(prompt: str) -> dict:
    """
    Full pipeline:
      1. Generate image via Hugging Face FLUX.1-schnell
      2. Generate lore via OpenRouter (:nitro for speed)
      3. Process image into full + thumbnail
    Runs image and lore generation in PARALLEL for speed.
    """

    # ✅ Run image and lore generation IN PARALLEL — cuts total time in half
    image_task = asyncio.create_task(_safe_generate_image(prompt))
    lore_task  = asyncio.create_task(_safe_generate_lore(prompt))

    (image_bytes, image_error), lore = await asyncio.gather(image_task, lore_task)

    # --- PROCESS IMAGE ---
    try:
        images = process_creature_images(image_bytes)
    except Exception as e:
        print(f"Image processing failed: {e}")
        images = {"full": image_bytes, "thumb": image_bytes}

    return {
        "lore":        normalize_lore(lore, prompt),
        "images":      images,
        "image_error": image_error,   # None when the real image was generated
    }


# ---------------------------------------------------------------------------
# LORE NORMALIZATION — never trust LLM output shape
# ---------------------------------------------------------------------------

_LORE_TEXT_LIMITS = {
    "title": 255, "subtitle": 255,
    "backstory": 4000, "weakness": 2000, "ability": 2000,
}


def _clean_text(value, limit: int, default: str = "") -> str:
    if value is None or isinstance(value, (dict, list)):
        return default
    text = str(value).strip()
    return text[:limit] if text else default


def _clean_stat(value, default: int = 50) -> int:
    try:
        n = int(round(float(str(value).strip().rstrip("%"))))
    except (TypeError, ValueError):
        return default
    return max(0, min(100, n))


def _clean_rarity(value) -> str:
    text = str(value or "").strip().lower()
    for tier in RARITY_TIERS:
        if text == tier.lower():
            return tier
    # "Very Rare", "Legendary!" etc. — pick the highest tier mentioned
    for tier in reversed(RARITY_TIERS):
        if tier.lower() in text:
            return tier
    return "Common"


def normalize_lore(raw, prompt: str = "") -> dict:
    """
    Coerce whatever the LLM returned into the exact shape the DB and API
    expect: bounded strings, a valid rarity tier, and integer stats 0-100.
    Missing pieces are filled from the fallback lore.
    """
    if not isinstance(raw, dict):
        raw = {}
    fallback = generate_fallback_lore(prompt)

    lore = {
        field: _clean_text(raw.get(field), limit, fallback[field])
        for field, limit in _LORE_TEXT_LIMITS.items()
    }
    lore["rarity"] = _clean_rarity(raw.get("rarity"))

    stats = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
    lore["stats"] = {
        key: _clean_stat(stats.get(key), fallback["stats"][key])
        for key in ("intensity", "stealth", "rift_affinity")
    }
    return lore


async def _safe_generate_image(prompt: str) -> tuple[bytes, Optional[str]]:
    """Returns (image_bytes, error_message). On failure, a placeholder image."""
    try:
        print("Generating image...")
        result, provider = await generate_image(prompt)
        print(f"Image generated successfully ({provider}).")
        return result, None
    except Exception as e:
        reason = str(e) if isinstance(e, ImageGenerationError) else repr(e)
        print(f"Image failed: {reason}")
        print("Using fallback image.")
        return generate_fallback_image(), reason


async def _safe_generate_lore(prompt: str) -> dict:
    try:
        print("Generating lore (OpenRouter)...")
        result = await generate_lore_openrouter(prompt)
        print("Lore generated successfully.")
        return result
    except Exception as e:
        print(f"Lore failed: {e}")
        print("Using fallback lore.")
        return generate_fallback_lore(prompt)


# ---------------------------------------------------------------------------
# TEST RUN
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    prompt = "shadow demon with glowing red eyes and wings"
    result = asyncio.run(generate_creature(prompt))

    print("\n=== LORE RESULT ===")
    print(json.dumps(result["lore"], indent=2))

    print("\n=== IMAGE ===")
    print(f"full: {len(result['images']['full'])} bytes, thumb: {len(result['images']['thumb'])} bytes")