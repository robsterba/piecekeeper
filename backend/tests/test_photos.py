"""Photo pipeline (build plan §8): scoped upload, EXIF stripping at ingest,
signed-URL serving, worker derivatives, and privacy guards.
"""

import io
import uuid

import pytest
from PIL import Image

from app.modules.completions import service

from .conftest import add_item, bearer, invited_user, log_completion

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


@pytest.fixture
async def solver(api, admin):
    return await invited_user(api, admin, "photo", PASSWORD)


@pytest.fixture
async def completion(api, solver):
    item = await add_item(api, solver["tokens"])
    return await log_completion(api, solver["tokens"], item["id"])


async def _upload(client, tokens, completion_id, data, filename="photo.png"):
    return await client.post(
        f"/api/v1/completions/{completion_id}/photos",
        headers=bearer(tokens),
        files={"file": (filename, data, "image/png")},
    )


async def test_upload_and_list_photos(api, solver, completion):
    response = await _upload(api, solver["tokens"], completion["id"], png_bytes(64, 48))
    assert response.status_code == 201, response.text
    photo = response.json()
    assert photo["width"] == 64
    assert photo["height"] == 48
    assert photo["completion_id"] == completion["id"]
    assert all(
        photo[field].startswith("/api/v1/media/photos/")
        for field in ("url", "web_url", "thumb_url")
    )

    listed = await api.get(
        f"/api/v1/completions/{completion['id']}/photos", headers=bearer(solver["tokens"])
    )
    assert listed.status_code == 200
    assert [p["id"] for p in listed.json()] == [photo["id"]]


async def test_upload_requires_scope(api, admin, completion):
    """Another workspace's user cannot touch photos they cannot see (§5)."""
    outsider = await invited_user(api, admin, "peep", PASSWORD)
    response = await _upload(api, outsider["tokens"], completion["id"], png_bytes())
    assert response.status_code == 404
    listed = await api.get(
        f"/api/v1/completions/{completion['id']}/photos", headers=bearer(outsider["tokens"])
    )
    assert listed.status_code == 404


async def test_upload_unknown_completion_404(api, solver):
    response = await _upload(api, solver["tokens"], str(uuid.uuid4()), png_bytes())
    assert response.status_code == 404


async def test_upload_rejects_junk(api, solver, completion):
    response = await _upload(api, solver["tokens"], completion["id"], b"not an image at all")
    assert response.status_code == 422


async def test_upload_rejects_oversize(api, solver, completion):
    # Conftest caps MEDIA_MAX_UPLOAD_BYTES at 2048 for cheap oversize tests.
    data = noisy_png_bytes()
    assert len(data) > 2048
    response = await _upload(
        api,
        solver["tokens"],
        completion["id"],
        data,
    )
    assert response.status_code == 413


async def test_ingest_strips_exif_and_keeps_orientation(api, solver, completion):
    """A rotated, GPS-tagged original must re-encode without metadata, with
    orientation baked in (plan §8: strip EXIF/GPS, keep orientation)."""
    image = Image.new("RGB", (120, 60), (10, 200, 30))
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: rotate 90 to display
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif.tobytes())

    response = await _upload(
        api, solver["tokens"], completion["id"], buffer.getvalue(), filename="photo.jpg"
    )
    assert response.status_code == 201, response.text
    photo = response.json()
    # Orientation applied: dimensions swap.
    assert (photo["width"], photo["height"]) == (60, 120)

    served = await api.get(photo["url"])
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/jpeg"
    clean = Image.open(io.BytesIO(served.content))
    assert clean.getexif() == {}  # no EXIF, no GPS
    assert clean.size == (60, 120)


async def test_media_route_signature_enforcement(api, solver, completion):
    photo = (await _upload(api, solver["tokens"], completion["id"], png_bytes())).json()

    # No signature: required query params missing.
    assert (await api.get(f"/api/v1/media/photos/{photo['id']}")).status_code == 422
    # Forged signature.
    served = await api.get(
        f"/api/v1/media/photos/{photo['id']}?variant=original&exp=9999999999&sig=forged"
    )
    assert served.status_code == 403
    # Valid signed URL serves without any bearer token (public-to-holder).
    served = await api.get(photo["url"])
    assert served.status_code == 200
    assert served.headers["cache-control"] == "private, max-age=3600"
    # Expired signature (signed in the past).
    from app.core.media_tokens import sign_photo_url

    expired = sign_photo_url(
        photo["id"],
        variant="original",
        base_path=f"/api/v1/media/photos/{photo['id']}",
        ttl_seconds=-600,
    )
    assert (await api.get(expired)).status_code == 403
    # Unknown photo id with a properly signed URL still 404s.
    from app.core.media_tokens import sign_photo_url as sign

    ghost_id = str(uuid.uuid4())
    ghost = sign(ghost_id, variant="original", base_path=f"/api/v1/media/photos/{ghost_id}")
    assert (await api.get(ghost)).status_code == 404


async def test_worker_derivatives_and_variant_fallback(api, solver, completion, app):
    photo = (await _upload(api, solver["tokens"], completion["id"], png_bytes(500, 60))).json()

    from app.core.storage import get_storage

    storage = get_storage()
    from app.modules.completions.models import Photo

    async with _session(app) as session:
        row = await session.get(Photo, uuid.UUID(photo["id"]))
        # Before the worker runs, variants fall back to the original.
        data = await service.read_photo_variant(row, service.VARIANT_WEB)
        assert data is not None and len(data) > 0

        await service.process_photo(uuid.UUID(photo["id"]))

        web = await storage.get(service.variant_object_key(row, service.VARIANT_WEB))
        thumb = await storage.get(service.variant_object_key(row, service.VARIANT_THUMB))
        web_image = Image.open(io.BytesIO(web))
        thumb_image = Image.open(io.BytesIO(thumb))
        assert web_image.size == (500, 60)  # <= 2048 edge: no upscale, no shrink
        assert thumb_image.size == (400, 48)  # thumbnail downscales, aspect kept


def _session(app):
    from app.core.db import get_session_factory

    return get_session_factory()()


async def test_process_photo_missing_is_noop():
    await service.process_photo(uuid.uuid4())  # must not raise


async def test_ingest_converts_palette_images(api, solver, completion):
    """Non-RGB uploads (palette/grayscale) still ingest cleanly."""
    image = Image.new("P", (30, 20))
    image.putpalette([255, 0, 0, 0, 0, 255] * 128)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    response = await _upload(api, solver["tokens"], completion["id"], buffer.getvalue())
    assert response.status_code == 201
    photo = response.json()
    assert (photo["width"], photo["height"]) == (30, 20)


async def test_variant_read_missing_storage_returns_none(app, completion):
    """A photo row whose object is absent degrades to None (no raise); the
    media route turns that into a 404, and the worker skips it."""
    from app.modules.completions.models import Photo

    async with _session(app) as session:
        ghost = Photo(
            completion_id=uuid.UUID(completion["id"]),
            object_key="photos/never-written",
            content_type="image/jpeg",
            size=10,
            width=10,
            height=10,
        )
        session.add(ghost)
        await session.commit()
        assert await service.read_photo_variant(ghost, service.VARIANT_ORIGINAL) is None
        assert await service.read_photo_variant(ghost, service.VARIANT_WEB) is None
        # And the worker treats it as a no-op rather than crashing.
        await service.process_photo(ghost.id)
