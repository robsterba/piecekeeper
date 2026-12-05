"""Catalog service: the global puzzle catalog and its dedupe rules.

The catalog is shared across all workspaces; entries are deduplicated so one
puzzle has one catalog row regardless of who scans or types it in.
"""

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import BarcodeLookup, Puzzle
from app.modules.catalog.providers import LookupProvider

# Task names deferred to the worker (see catalog.tasks).
ENRICH_TASK = "catalog.enrich_barcode"

# A verified catalog row is authoritative; an unverified community entry is a
# strong hint the user should confirm on the add form (plan §6: confidence).
CATALOG_CONFIDENCE = 1.0
COMMUNITY_CONFIDENCE = 0.6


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
    source: str = "user",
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
        source=source,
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


@dataclass(frozen=True)
class LookupOutcome:
    """What the synchronous scan pipeline resolved, plus the barcode to enrich."""

    barcode: str
    puzzle: Puzzle | None
    source: Literal["catalog", "community", "provider"] | None
    confidence: float
    # A miss that configured providers have not been asked about yet: the
    # router defers ENRICH_TASK so a later scan may find it (plan §6).
    should_enrich: bool


async def lookup_barcode(session: AsyncSession, barcode: str) -> LookupOutcome:
    """Synchronous scan pipeline: local catalog -> community entries (plan §6).

    Providers are never called inline (the API stays fast); a miss with
    providers configured asks the worker to enrich, and the barcode_lookups
    cache keeps that from repeating.
    """
    from app.modules.catalog.providers import configured_providers

    normalized = normalize_barcode(barcode)
    puzzle = (
        await session.execute(select(Puzzle).where(Puzzle.barcode == normalized).limit(1))
    ).scalar_one_or_none()
    if puzzle is not None:
        if puzzle.verified:
            source: Literal["catalog", "community", "provider"] = "catalog"
        elif puzzle.source == "provider":
            source = "provider"
        else:
            source = "community"
        confidence = CATALOG_CONFIDENCE if puzzle.verified else COMMUNITY_CONFIDENCE
        return LookupOutcome(normalized, puzzle, source, confidence, should_enrich=False)

    cached = await session.get(BarcodeLookup, normalized)
    should_enrich = cached is None and bool(configured_providers())
    return LookupOutcome(normalized, None, None, 0.0, should_enrich=should_enrich)


async def enrich_barcode(
    session: AsyncSession, barcode: str, providers: list[LookupProvider]
) -> None:
    """Worker side of the pipeline (plan §6): ask each provider in priority
    order; on the first hit add an unverified catalog entry (source="provider")
    so the next scan resolves locally. Cache misses to avoid repeat calls.
    """
    normalized = normalize_barcode(barcode)
    if await session.get(BarcodeLookup, normalized) is not None:
        return  # another worker already ran for this barcode

    for provider in providers:
        try:
            match = await provider.lookup(normalized)
        except Exception:  # a flaky provider must not break the pipeline
            continue
        if match is not None:
            await find_or_create_puzzle(
                session,
                brand=match.brand,
                title=match.title,
                piece_count=match.piece_count,
                source="provider",
                barcode=normalized,
                artist=match.artist,
                dimensions=match.dimensions,
                image_url=match.image_url,
            )
            await _cache_lookup(session, normalized, provider.name, found=True)
            return
    await _cache_lookup(
        session, normalized, providers[-1].name if providers else "none", found=False
    )


async def _cache_lookup(session: AsyncSession, barcode: str, provider: str, *, found: bool) -> None:
    session.add(BarcodeLookup(barcode=barcode, provider=provider, found=found))
    try:
        await session.commit()
    except IntegrityError:
        # Lost a concurrent enrich race for the same barcode: keep theirs.
        await session.rollback()
