"""The real Upcitemdb adapter against a mocked transport: keyless free tier,
paid-key header, and the response mapping."""

import httpx
import pytest

from app.providers import Upcitemdb, UpstreamMatch

BARCODE = "4901234567890"

HIT = {
    "code": "OK",
    "total": 1,
    "items": [
        {
            "title": "Buffalo Games Puzzle 1000 pcs. Sunset Boardwalk",
            "brand": "Buffalo Games",
            "category": "Toys & Games",
            "images": ["https://img.example/box.jpg"],
        }
    ],
}


async def test_free_tier_needs_no_key(monkeypatch):
    """EXPLORER: no signup, no key — the request goes out bare."""
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.headers)
        return httpx.Response(200, json=HIT)

    match = await Upcitemdb().lookup(
        BARCODE, httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    assert "user_key" not in seen
    assert match == UpstreamMatch(
        brand="Buffalo Games",
        title="Buffalo Games Puzzle 1000 pcs. Sunset Boardwalk",
        piece_count=1000,
        image_url="https://img.example/box.jpg",
        source="upcitemdb",
    )


async def test_paid_key_is_sent_as_header(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("LOOKUP_UPCITEMDB_KEY", "dev-plan-key")
    get_settings.cache_clear()
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.headers)
        return httpx.Response(200, json=HIT)

    await Upcitemdb().lookup(BARCODE, httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    assert seen.get("user_key") == "dev-plan-key"


async def test_item_not_found_is_none():
    response = httpx.Response(404, json={"code": "ITEM_NOT_FOUND"})
    match = await Upcitemdb().lookup(
        BARCODE, httpx.AsyncClient(transport=httpx.MockTransport(lambda r: response))
    )
    assert match is None


async def test_rate_limit_raises_for_retry():
    response = httpx.Response(429, json={"code": "TOOMANYREQUESTS"})
    with pytest.raises(RuntimeError, match="rate limit"):
        await Upcitemdb().lookup(
            BARCODE, httpx.AsyncClient(transport=httpx.MockTransport(lambda r: response))
        )


async def test_non_ok_code_is_none():
    response = httpx.Response(200, json={"code": "SOME_GATEWAY_STATE"})
    match = await Upcitemdb().lookup(
        BARCODE, httpx.AsyncClient(transport=httpx.MockTransport(lambda r: response))
    )
    assert match is None


async def test_title_without_pieces_maps_to_zero():
    body = {"code": "OK", "items": [{"title": "Some Puzzle", "brand": "X"}]}
    match = await Upcitemdb().lookup(
        BARCODE,
        httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body))),
    )
    assert match is not None
    assert match.piece_count == 0
