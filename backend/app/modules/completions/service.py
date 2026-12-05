"""Completions service: logging solves against collection items.

Scoping rule (build plan §5): completions are visible only through their
item's workspace. Module boundary note: like the stats module, this module
reads the collection and catalog modules' tables (join conditions for
scoping and piece counts); writes and business rules stay in their owning
modules, reached through their service interfaces.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import bus
from app.modules.catalog.models import Puzzle
from app.modules.collection.models import (
    STATUS_TRADED_AWAY,
    STATUS_WISHLIST,
    CollectionItem,
)
from app.modules.completions.models import Completion, Photo
from app.modules.completions.schemas import CompletionCreate

if TYPE_CHECKING:
    from app.modules.completions.schemas import PhotoOut
from app.modules.workspace import service as workspace_service

NOT_COMPLETABLE_STATUSES = frozenset({STATUS_WISHLIST, STATUS_TRADED_AWAY})


class CompletionNotFound(Exception):
    """The completion does not exist or is not in any of the user's workspaces."""


class ItemNotCompletable(Exception):
    """The item's status cannot have completions (wishlist, traded away)."""


def pieces_per_minute(active_seconds: int, piece_count: int) -> float:
    """Normalized speed: pieces per minute of active solve time.

    Zero seconds (an untimed entry) or zero pieces yields 0.0 rather than
    a division error.
    """
    if active_seconds <= 0 or piece_count <= 0:
        return 0.0
    return round(piece_count / (active_seconds / 60.0), 2)


async def log_completion(
    session: AsyncSession, user_id: uuid.UUID, data: CompletionCreate
) -> tuple[Completion, int]:
    """Log a completion on a scoped item; returns (completion, piece_count).

    Publishes ``completion.logged`` on the in-process event bus after commit —
    the extension point for the future recommendations module (build plan §3).
    """
    from app.modules.collection import service as collection_service

    info = await collection_service.get_item_info(session, data.item_id, user_id)
    if info is None:
        raise CompletionNotFound()
    if info.status in NOT_COMPLETABLE_STATUSES:
        raise ItemNotCompletable()

    completion = Completion(
        item_id=data.item_id,
        user_id=user_id,
        finished_at=data.finished_at,
        active_seconds=data.active_seconds,
        mode=data.mode,
        group_size=data.group_size,
        notes=data.notes,
    )
    session.add(completion)
    await session.commit()

    await bus.publish(
        "completion.logged",
        {
            "completion_id": str(completion.id),
            "item_id": str(data.item_id),
            "workspace_id": str(info.workspace_id),
            "user_id": str(user_id),
            "piece_count": info.piece_count,
            "active_seconds": data.active_seconds,
            "mode": data.mode,
        },
    )
    return completion, info.piece_count


async def list_completions(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    item_id: uuid.UUID | None = None,
) -> list[tuple[Completion, Puzzle]]:
    """Completions across the user's workspaces, newest first, with puzzles."""
    workspace_ids = await workspace_service.list_workspace_ids(session, user_id)
    if not workspace_ids:
        return []
    stmt = (
        select(Completion, Puzzle)
        .join(CollectionItem, CollectionItem.id == Completion.item_id)
        .join(Puzzle, Puzzle.id == CollectionItem.puzzle_id)
        .where(CollectionItem.workspace_id.in_(workspace_ids))
    )
    if item_id is not None:
        stmt = stmt.where(Completion.item_id == item_id)
    stmt = stmt.order_by(Completion.finished_at.desc(), Completion.created_at.desc())
    rows = (await session.execute(stmt)).all()
    return [(row[0], row[1]) for row in rows]


async def delete_completion(
    session: AsyncSession, completion_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    """Delete a completion if its item is in one of the user's workspaces."""
    from app.modules.collection import service as collection_service

    completion = await session.get(Completion, completion_id)
    if completion is not None:
        info = await collection_service.get_item_info(session, completion.item_id, user_id)
    else:
        info = None
    if completion is None or info is None:
        raise CompletionNotFound()
    await session.delete(completion)
    await session.commit()


async def count_by_item(session: AsyncSession, item_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Completion counts per item id, for cards and exports."""
    if not item_ids:
        return {}
    stmt = (
        select(Completion.item_id, func.count())
        .where(Completion.item_id.in_(item_ids))
        .group_by(Completion.item_id)
    )
    return {item_id: count for item_id, count in (await session.execute(stmt)).all()}


# ---- Photos (build plan §8) -------------------------------------------------

PROCESS_TASK = "completions.process_photo"

# Worker-generated derivative variants of the stored original.
VARIANT_ORIGINAL = "original"
VARIANT_WEB = "web"  # long edge <= 2048px (plan §13 upload cap's display size)
VARIANT_THUMB = "thumb"  # long edge <= 400px, gallery grids
VARIANT_SUFFIXES = {VARIANT_WEB: ".web", VARIANT_THUMB: ".thumb"}
MEDIA_BASE_PATH = "/api/v1/media/photos"


class PhotoTooLarge(Exception):
    """Upload exceeds MEDIA_MAX_UPLOAD_BYTES (client-side resize should prevent it)."""


class PhotoInvalid(Exception):
    """The upload is not a decodable image."""


def variant_object_key(photo: Photo, variant: str) -> str:
    if variant in (VARIANT_ORIGINAL, ""):
        return photo.object_key
    return photo.object_key + VARIANT_SUFFIXES[variant]


async def _scoped_completion(
    session: AsyncSession, user_id: uuid.UUID, completion_id: uuid.UUID
) -> Completion:
    """A completion the user can see (its item is in one of their workspaces)."""
    from app.modules.collection import service as collection_service

    completion = await session.get(Completion, completion_id)
    if completion is not None:
        info = await collection_service.get_item_info(session, completion.item_id, user_id)
    else:
        info = None
    if completion is None or info is None:
        raise CompletionNotFound()
    return completion


async def ingest_photo(
    session: AsyncSession,
    user_id: uuid.UUID,
    completion_id: uuid.UUID,
    data: bytes,
) -> Photo:
    """Store one upload against a scoped completion (plan §8).

    Ingest normalizes to JPEG: re-encoding strips EXIF/GPS (privacy) and
    exif_transpose first bakes orientation in (keep orientation). The worker
    later generates web/thumb derivatives; the original always serves.
    """
    from io import BytesIO

    from PIL import Image, ImageOps, UnidentifiedImageError

    from app.core.config import get_settings
    from app.core.storage import get_storage
    from app.core.tasks import defer

    if len(data) > get_settings().media_max_upload_bytes:
        raise PhotoTooLarge()
    await _scoped_completion(session, user_id, completion_id)

    try:
        image: Image.Image = Image.open(BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError):
        raise PhotoInvalid() from None
    image = ImageOps.exif_transpose(image)
    if image.mode != "RGB":
        image = image.convert("RGB")
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=90)

    photo = Photo(
        completion_id=completion_id,
        object_key=f"photos/{uuid.uuid4()}",
        content_type="image/jpeg",
        size=buffer.getbuffer().nbytes,
        width=image.width,
        height=image.height,
    )
    await get_storage().put(photo.object_key, buffer.getvalue(), "image/jpeg")
    session.add(photo)
    await session.commit()
    await defer(PROCESS_TASK, photo_id=str(photo.id))
    return photo


async def list_photos(
    session: AsyncSession, user_id: uuid.UUID, completion_id: uuid.UUID
) -> list[Photo]:
    await _scoped_completion(session, user_id, completion_id)
    stmt = (
        select(Photo)
        .where(Photo.completion_id == completion_id)
        .order_by(Photo.created_at.asc(), Photo.id.asc())
    )
    return list((await session.execute(stmt)).scalars())


async def get_photo(session: AsyncSession, photo_id: uuid.UUID) -> Photo | None:
    return await session.get(Photo, photo_id)


async def read_photo_variant(photo: Photo, variant: str) -> bytes | None:
    """Bytes for a variant, falling back to the original if the worker has
    not produced derivatives yet (originals always exist at ingest)."""
    from app.core.storage import StorageNotFound, get_storage

    storage = get_storage()
    try:
        return await storage.get(variant_object_key(photo, variant))
    except StorageNotFound:
        if variant == VARIANT_ORIGINAL:
            return None
        try:
            return await storage.get(photo.object_key)
        except StorageNotFound:
            return None


async def process_photo(photo_id: uuid.UUID) -> None:
    """Worker job: generate web + thumb derivatives of an ingested photo.

    Idempotent: re-running overwrites the derivative keys.
    """
    from io import BytesIO

    from PIL import Image

    from app.core.db import get_session_factory
    from app.core.storage import get_storage

    async with get_session_factory()() as session:
        photo = await session.get(Photo, photo_id)
        if photo is None:
            return  # deleted between defer and run; nothing to do
        original = await read_photo_variant(photo, VARIANT_ORIGINAL)
        if original is None:
            return
        image = Image.open(BytesIO(original))
        for variant, max_edge in ((VARIANT_WEB, 2048), (VARIANT_THUMB, 400)):
            derivative = image.copy()
            derivative.thumbnail((max_edge, max_edge))  # aspect-preserving, never upscales
            buffer = BytesIO()
            derivative.save(buffer, format="JPEG", quality=85)
            await get_storage().put(
                variant_object_key(photo, variant), buffer.getvalue(), "image/jpeg"
            )


def photo_out(photo: Photo) -> PhotoOut:
    """PhotoOut with signed media URLs (img tags cannot carry bearer tokens)."""
    from app.core.media_tokens import sign_photo_url
    from app.modules.completions.schemas import PhotoOut

    base = f"{MEDIA_BASE_PATH}/{photo.id}"
    return PhotoOut(
        id=photo.id,
        completion_id=photo.completion_id,
        width=photo.width,
        height=photo.height,
        created_at=photo.created_at,
        url=sign_photo_url(str(photo.id), variant=VARIANT_ORIGINAL, base_path=base),
        web_url=sign_photo_url(str(photo.id), variant=VARIANT_WEB, base_path=base),
        thumb_url=sign_photo_url(str(photo.id), variant=VARIANT_THUMB, base_path=base),
    )
