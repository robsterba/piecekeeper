"""Completions service: logging solves against collection items.

Scoping rule (build plan §5): completions are visible only through their
item's workspace. Module boundary note: like the stats module, this module
reads the collection and catalog modules' tables (join conditions for
scoping and piece counts); writes and business rules stay in their owning
modules, reached through their service interfaces.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import bus
from app.modules.catalog.models import Puzzle
from app.modules.collection.models import (
    STATUS_TRADED_AWAY,
    STATUS_WISHLIST,
    CollectionItem,
)
from app.modules.completions.models import Completion
from app.modules.completions.schemas import CompletionCreate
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


async def count_by_item(
    session: AsyncSession, item_ids: list[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """Completion counts per item id, for cards and exports."""
    if not item_ids:
        return {}
    stmt = (
        select(Completion.item_id, func.count())
        .where(Completion.item_id.in_(item_ids))
        .group_by(Completion.item_id)
    )
    return {
        item_id: count for item_id, count in (await session.execute(stmt)).all()
    }
