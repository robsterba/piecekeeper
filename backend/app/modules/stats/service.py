"""Stats service: aggregations over the current user's completions.

Module boundary note (same documented exception as completions): this module
imports other modules' tables read-only for aggregation. All math lives here
as pure functions so it is unit-testable without a database.
"""

import uuid

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import Puzzle
from app.modules.collection.models import CollectionItem
from app.modules.completions.models import Completion
from app.modules.completions.service import pieces_per_minute
from app.modules.stats.schemas import BucketOut, StatsSummaryOut
from app.modules.workspace import service as workspace_service

# Piece-count buckets used across dashboards (build plan §4: compare times
# across sizes via pieces/min, not raw time).
BUCKETS: tuple[tuple[int, int | None, str], ...] = (
    (0, 499, "<500"),
    (500, 999, "500-999"),
    (1000, 1499, "1000-1499"),
    (1500, 1999, "1500-1999"),
    (2000, 2999, "2000-2999"),
    (3000, None, "3000+"),
)


def bucket_label(piece_count: int) -> str:
    """Bucket label for a piece count (pure; unit-tested)."""
    for low, high, label in BUCKETS:
        if high is None or low <= piece_count <= high:
            return label
    return BUCKETS[-1][2]


def _bucket_case():
    # CASE producing the bucket label; ranges are disjoint so order is safe.
    conditions = [
        (
            Puzzle.piece_count >= low if high is None else Puzzle.piece_count.between(low, high),
            label,
        )
        for low, high, label in BUCKETS
    ]
    return case(*conditions)


async def summary(session: AsyncSession, user_id: uuid.UUID) -> StatsSummaryOut:
    """Aggregate the user's completions overall and per piece-count bucket."""
    workspace_ids = await workspace_service.list_workspace_ids(session, user_id)

    zero = StatsSummaryOut(
        completions=0,
        total_active_seconds=0,
        total_pieces=0,
        pieces_per_minute=0.0,
        by_bucket=[
            BucketOut(
                label=label,
                completions=0,
                total_active_seconds=0,
                total_pieces=0,
                pieces_per_minute=0.0,
            )
            for _, _, label in BUCKETS
        ],
    )
    if not workspace_ids:
        return zero

    bucket_expr = _bucket_case()
    stmt = (
        select(
            bucket_expr.label("bucket"),
            func.count().label("completions"),
            func.coalesce(func.sum(Completion.active_seconds), 0).label("seconds"),
            func.coalesce(func.sum(Puzzle.piece_count), 0).label("pieces"),
        )
        .join(CollectionItem, CollectionItem.id == Completion.item_id)
        .join(Puzzle, Puzzle.id == CollectionItem.puzzle_id)
        .where(CollectionItem.workspace_id.in_(workspace_ids))
        .group_by(bucket_expr)
    )
    rows = (await session.execute(stmt)).all()

    by_bucket: dict[str, BucketOut] = {}
    total_completions = 0
    total_seconds = 0
    total_pieces = 0
    for bucket, completions, seconds, pieces in rows:
        total_completions += completions
        total_seconds += seconds
        total_pieces += pieces
        by_bucket[bucket] = BucketOut(
            label=bucket,
            completions=completions,
            total_active_seconds=seconds,
            total_pieces=pieces,
            pieces_per_minute=pieces_per_minute(seconds, pieces),
        )

    return StatsSummaryOut(
        completions=total_completions,
        total_active_seconds=total_seconds,
        total_pieces=total_pieces,
        pieces_per_minute=pieces_per_minute(total_seconds, total_pieces),
        by_bucket=[
            by_bucket.get(
                label,
                BucketOut(
                    label=label,
                    completions=0,
                    total_active_seconds=0,
                    total_pieces=0,
                    pieces_per_minute=0.0,
                ),
            )
            for _, _, label in BUCKETS
        ],
    )
