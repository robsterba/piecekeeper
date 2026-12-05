"""Catalog service: the global puzzle catalog and its dedupe rules.

The catalog is shared across all workspaces; entries are deduplicated so one
puzzle has one catalog row regardless of who scans or types it in.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import Puzzle


def normalize_barcode(barcode: str) -> str:
    return barcode.strip()


def _normalize_text(value: str) -> str:
    return " ".join(value.split()).strip()


async def find_or_create_puzzle(
    session: AsyncSession,
    *,
    brand: str,
    title: str,
    piece_count: int,
    barcode: str | None = None,
    artist: str | None = None,
    dimensions: str | None = None,
    image_url: str | None = None,
    contributing_workspace_id: uuid.UUID | None = None,
) -> tuple[Puzzle, bool]:
    """Find an existing catalog entry or create one. Returns (puzzle, created).

    Dedupe rules (build plan §4, tests focus "dedupe rules"):
    - a barcode always matches exactly (normalized); the first entry wins and
      new details are NOT overwritten (community verification is Phase 4)
    - without a barcode, (brand, title, piece_count) identifies the puzzle
    """
    brand = _normalize_text(brand)
    title = _normalize_text(title)
    artist = _normalize_text(artist) if artist else None
    barcode = normalize_barcode(barcode) if barcode else None

    stmt = select(Puzzle)
    if barcode:
        stmt = stmt.where(Puzzle.barcode == barcode)
    else:
        stmt = stmt.where(
            Puzzle.brand == brand,
            Puzzle.title == title,
            Puzzle.piece_count == piece_count,
        )
    existing = (await session.execute(stmt.limit(1))).scalar_one_or_none()
    if existing is not None:
        return existing, False

    puzzle = Puzzle(
        barcode=barcode,
        brand=brand,
        title=title,
        piece_count=piece_count,
        artist=artist,
        dimensions=dimensions.strip() if dimensions else None,
        image_url=image_url.strip() if image_url else None,
        source="user",
        verified=False,
        workspace_id=contributing_workspace_id,
    )
    session.add(puzzle)
    try:
        await session.flush()
    except IntegrityError:
        # Lost a concurrent insert race on the unique barcode index (first
        # entry wins): roll back and return the existing row.
        await session.rollback()
        existing = (await session.execute(stmt.limit(1))).scalar_one_or_none()
        if existing is not None:
            return existing, False
        raise
    return puzzle, True


async def get_puzzle(session: AsyncSession, puzzle_id: uuid.UUID) -> Puzzle | None:
    return await session.get(Puzzle, puzzle_id)
