"""Box images (v0.4.0): upload rights mirror catalog corrections (superuser
any, contributor own-unverified), the public media route serves logged-out,
re-upload replaces, and ingest strips metadata like the photo pipeline."""

import io
import uuid

import pytest
from PIL import Image

from .conftest import add_item, bearer, invited_user

PASSWORD = "correct-horse-battery"


def png_bytes(width=64, height=48, color=(120, 40, 200)) -> bytes:
    image = Image.new("RGB", (width, height), color)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def noisy_png_bytes(width=300, height=300) -> bytes:
    """Random-noise PNG: incompressible, so it reliably exceeds the test cap."""
    image = Image.effect_noise((width, height), 60).convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


async def _upload(client, tokens, puzzle_id, data, filename="box.png"):
    return await client.post(
        f"/api/v1/catalog/puzzles/{puzzle_id}/image",
        headers=bearer(tokens),
        files={"file": (filename, data, "image/png")},
    )


@pytest.fixture
async def owner(api, admin):
    return await invited_user(api, admin, "imgowner", PASSWORD)


def unique_puzzle() -> dict:
    marker = uuid.uuid4().hex[:6]
    return {"brand": f"Brand {marker}", "title": f"Title {marker}", "piece_count": 500}


async def _own_entry(api, tokens):
    """A fresh unverified catalog entry contributed by this user's workspace."""
    item = await add_item(api, tokens, puzzle=unique_puzzle())
    return item["puzzle"]["id"]


async def test_contributor_uploads_and_media_serves_publicly(api, owner):
    puzzle_id = await _own_entry(api, owner["tokens"])

    response = await _upload(api, owner["tokens"], puzzle_id, png_bytes())
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["image_url"] == f"/api/v1/media/catalog/{puzzle_id}"
    assert body["verified"] is False  # an image never verifies an entry

    # Public media route: no bearer token at all.
    served = await api.get(body["image_url"])
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/jpeg"
    image = Image.open(io.BytesIO(served.content))
    assert image.format == "JPEG"  # normalized, EXIF stripped
    assert image.size == (64, 48)


async def test_media_route_404_without_image(api, owner):
    puzzle_id = await _own_entry(api, owner["tokens"])
    response = await api.get(f"/api/v1/media/catalog/{puzzle_id}")
    assert response.status_code == 404


async def test_superuser_can_upload_to_verified_entry(api, admin, owner):
    barcode = f"4{uuid.uuid4().hex[:12]}"
    item = await add_item(
        api,
        owner["tokens"],
        puzzle={"brand": "Brand V", "title": "Title V", "piece_count": 750, "barcode": barcode},
    )
    puzzle_id = item["puzzle"]["id"]
    confirmed = await api.post(
        f"/api/v1/catalog/puzzles/{puzzle_id}/confirm", headers=bearer(admin["tokens"])
    )
    assert confirmed.status_code == 200

    response = await _upload(api, admin["tokens"], puzzle_id, png_bytes())
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["verified"] is True  # stays verified, provenance untouched
    assert body["verified_by_user_id"] == admin["user"]["id"]

    # A regular user (even the owner) cannot replace it anymore.
    denied = await _upload(api, owner["tokens"], puzzle_id, png_bytes())
    assert denied.status_code == 409


async def test_stranger_cannot_upload_to_unverified_entry(api, admin, owner):
    puzzle_id = await _own_entry(api, owner["tokens"])
    stranger = await invited_user(api, admin, "imgstranger", PASSWORD)
    response = await _upload(api, stranger["tokens"], puzzle_id, png_bytes())
    assert response.status_code == 403
    assert "contributing workspace" in response.json()["detail"]


async def test_reupload_replaces_the_image(api, owner):
    puzzle_id = await _own_entry(api, owner["tokens"])
    first = await _upload(api, owner["tokens"], puzzle_id, png_bytes(color=(255, 0, 0)))
    assert first.status_code == 200
    second = await _upload(api, owner["tokens"], puzzle_id, png_bytes(color=(0, 0, 255)))
    assert second.status_code == 200

    served = await api.get(f"/api/v1/media/catalog/{puzzle_id}")
    image = Image.open(io.BytesIO(served.content))
    red, _green, blue = image.getpixel((8, 8))
    assert blue > 200 and red < 50  # the latest upload wins (JPEG q90 shifts values a little)


async def test_upload_rejects_junk_and_oversize(api, owner):
    puzzle_id = await _own_entry(api, owner["tokens"])

    junk = await api.post(
        f"/api/v1/catalog/puzzles/{puzzle_id}/image",
        headers=bearer(owner["tokens"]),
        files={"file": ("box.txt", b"not an image at all", "text/plain")},
    )
    assert junk.status_code == 422

    data = noisy_png_bytes()
    assert len(data) > 2048  # conftest caps MEDIA_MAX_UPLOAD_BYTES at 2048
    oversize = await _upload(api, owner["tokens"], puzzle_id, data)
    assert oversize.status_code == 413


async def test_upload_missing_puzzle_is_404(api, owner):
    response = await _upload(api, owner["tokens"], uuid.uuid4(), png_bytes())
    assert response.status_code == 404
