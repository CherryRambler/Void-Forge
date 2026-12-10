import asyncio
from io import BytesIO

import pytest
from PIL import Image

import generation
from image_utils import process_creature_images
from tests.test_api import client  # noqa: F401  (fixture)


def test_fallback_image_is_a_valid_png():
    data = generation.generate_fallback_image()
    img = Image.open(BytesIO(data))
    img.load()  # raises on a corrupt file
    assert img.format == "PNG" and img.size == (1024, 1024)

    processed = process_creature_images(data)
    for key in ("full", "thumb"):
        out = Image.open(BytesIO(processed[key]))
        out.load()
        assert out.format == "WEBP"


def test_text_to_image_uses_inference_client(monkeypatch):
    calls = {}

    class FakeClient:
        def __init__(self, **kwargs):
            calls["init"] = kwargs

        def text_to_image(self, prompt, **kwargs):
            calls["prompt"], calls["kwargs"] = prompt, kwargs
            return Image.new("RGB", (1024, 1024), (1, 2, 3))

    import huggingface_hub
    monkeypatch.setattr(huggingface_hub, "InferenceClient", FakeClient)
    monkeypatch.setattr(generation, "HF_API_KEY", "hf_test")

    data = asyncio.run(generation.generate_image_huggingface("a frost wraith"))

    assert Image.open(BytesIO(data)).size == (1024, 1024)
    assert calls["init"]["provider"] == "auto"
    assert calls["init"]["api_key"] == "hf_test"
    assert calls["kwargs"]["model"] == "black-forest-labs/FLUX.1-schnell"
    assert calls["prompt"].endswith("a frost wraith")
    assert calls["prompt"].startswith("pixel art sprite")


class _HTTPError(Exception):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.response = type("R", (), {"status_code": status})()


@pytest.mark.parametrize("status,needle", [
    (401, "HF_API_KEY"), (402, "credits"), (403, "Inference Providers"),
    (404, "not available"), (429, "rate limit"), (503, "loading"), (500, "500"),
])
def test_hf_errors_become_readable_messages(monkeypatch, status, needle):
    class FailingClient:
        def __init__(self, **kwargs):
            pass

        def text_to_image(self, *a, **kw):
            raise _HTTPError(status)

    import huggingface_hub
    monkeypatch.setattr(huggingface_hub, "InferenceClient", FailingClient)
    monkeypatch.setattr(generation, "HF_API_KEY", "hf_test")

    with pytest.raises(generation.ImageGenerationError, match=needle):
        asyncio.run(generation.generate_image_huggingface("x"))


def test_missing_api_key(monkeypatch):
    monkeypatch.setattr(generation, "HF_API_KEY", None)
    with pytest.raises(generation.ImageGenerationError, match="HF_API_KEY"):
        asyncio.run(generation.generate_image_huggingface("x"))


def test_generate_reports_image_failure_and_serves_placeholder(client, monkeypatch):  # noqa: F811
    async def failing_image(prompt):
        raise generation.ImageGenerationError("Hugging Face free credits are used up for this month (402).")

    monkeypatch.setattr(generation, "generate_image_huggingface", failing_image)

    r = client.post("/generate", json={"prompt": "a creature with no image"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "402" in body["image_warning"]

    img = client.get(f"/images/{body['creature_id']}/full")
    assert img.status_code == 200
    Image.open(BytesIO(img.content)).load()  # placeholder must be a real image


def test_successful_generation_has_no_warning(client):  # noqa: F811
    r = client.post("/generate", json={"prompt": "a healthy creature"})
    assert r.status_code == 200
    assert r.json()["image_warning"] is None
