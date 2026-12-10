import asyncio
import base64
from io import BytesIO

import httpx
import pytest
from PIL import Image

import generation


def _jpeg() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (32, 32), (0, 128, 0)).save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture
def mock_http(monkeypatch):
    """Route generation's httpx calls to a handler set by the test."""
    state = {"handler": None, "requests": []}
    real_client = httpx.AsyncClient

    def factory(*args, **kwargs):
        def handle(request):
            state["requests"].append(request)
            return state["handler"](request)
        kwargs["transport"] = httpx.MockTransport(handle)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(generation.httpx, "AsyncClient", factory)
    return state


def test_pollinations_success(mock_http):
    img = _jpeg()
    mock_http["handler"] = lambda r: httpx.Response(200, content=img, headers={"content-type": "image/jpeg"})
    data = asyncio.run(generation.generate_image_pollinations("a stone golem"))
    assert data == img
    req = mock_http["requests"][0]
    assert req.url.host == "image.pollinations.ai"
    assert "a%20stone%20golem" in str(req.url)
    assert req.url.params["nologo"] == "true"


@pytest.mark.parametrize("status,ctype,needle", [
    (429, "text/plain", "rate limit"), (500, "text/plain", "500"), (200, "text/html", "did not return an image"),
])
def test_pollinations_errors(mock_http, status, ctype, needle):
    mock_http["handler"] = lambda r: httpx.Response(status, content=b"x", headers={"content-type": ctype})
    with pytest.raises(generation.ImageGenerationError, match=needle):
        asyncio.run(generation.generate_image_pollinations("x"))


def test_cloudflare_success(mock_http, monkeypatch):
    monkeypatch.setattr(generation, "CF_ACCOUNT_ID", "acc123")
    monkeypatch.setattr(generation, "CF_API_TOKEN", "tok")
    img = _jpeg()
    mock_http["handler"] = lambda r: httpx.Response(
        200, json={"success": True, "result": {"image": base64.b64encode(img).decode()}})
    assert asyncio.run(generation.generate_image_cloudflare("x")) == img
    req = mock_http["requests"][0]
    assert req.url.path == "/client/v4/accounts/acc123/ai/run/@cf/black-forest-labs/flux-1-schnell"
    assert req.headers["authorization"] == "Bearer tok"


@pytest.mark.parametrize("status,needle", [(401, "token"), (429, "daily allowance"), (500, "500")])
def test_cloudflare_errors(mock_http, monkeypatch, status, needle):
    monkeypatch.setattr(generation, "CF_ACCOUNT_ID", "acc")
    monkeypatch.setattr(generation, "CF_API_TOKEN", "tok")
    mock_http["handler"] = lambda r: httpx.Response(status, json={"success": False})
    with pytest.raises(generation.ImageGenerationError, match=needle):
        asyncio.run(generation.generate_image_cloudflare("x"))


def _fake(result=None, error=None, calls=None, name=""):
    async def fn(prompt):
        if calls is not None:
            calls.append(name)
        if error:
            raise generation.ImageGenerationError(error)
        return result
    return fn


def test_chain_falls_through_to_next_provider(monkeypatch):
    calls = []
    monkeypatch.setenv("IMAGE_PROVIDERS", "huggingface,pollinations")
    monkeypatch.setattr(generation, "generate_image_huggingface", _fake(error="credits (402)", calls=calls, name="hf"))
    monkeypatch.setattr(generation, "generate_image_pollinations", _fake(result=b"IMG", calls=calls, name="poll"))
    data, provider = asyncio.run(generation.generate_image("x"))
    assert (data, provider, calls) == (b"IMG", "Pollinations", ["hf", "poll"])


def test_chain_uses_cloudflare_first_when_configured(monkeypatch):
    calls = []
    monkeypatch.setenv("IMAGE_PROVIDERS", "cloudflare,huggingface,pollinations")
    monkeypatch.setattr(generation, "CF_ACCOUNT_ID", "acc")
    monkeypatch.setattr(generation, "CF_API_TOKEN", "tok")
    monkeypatch.setattr(generation, "generate_image_cloudflare", _fake(result=b"CF", calls=calls, name="cf"))
    monkeypatch.setattr(generation, "generate_image_huggingface", _fake(result=b"HF", calls=calls, name="hf"))
    assert asyncio.run(generation.generate_image("x")) == (b"CF", "Cloudflare")
    assert calls == ["cf"]


def test_chain_skips_unconfigured_cloudflare(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDERS", "cloudflare,huggingface,pollinations")
    monkeypatch.setattr(generation, "CF_ACCOUNT_ID", "")
    assert generation._image_provider_order() == ["huggingface", "pollinations"]


def test_chain_reports_every_failure(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDERS", "huggingface,pollinations")
    monkeypatch.setattr(generation, "generate_image_huggingface", _fake(error="credits used up (402)"))
    monkeypatch.setattr(generation, "generate_image_pollinations", _fake(error="rate limit (429)"))
    with pytest.raises(generation.ImageGenerationError) as e:
        asyncio.run(generation.generate_image("x"))
    assert "Hugging Face: credits used up (402)" in str(e.value)
    assert "Pollinations: rate limit (429)" in str(e.value)
