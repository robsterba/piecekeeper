import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.deps import current_user
from app.modules.auth.models import User
from app.modules.catalog import service
from app.modules.catalog.models import Puzzle
from app.modules.catalog.schemas import PuzzleOut

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get(
    "/puzzles",
    response_model=list[PuzzleOut],
    summary="Search the puzzle catalog (title, brand, artist, or exact barcode)",
)
async def search_puzzles(
    q: str | None = None,
    barcode: str | None = None,
    limit: int = Query(20, ge=1, le=50),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[PuzzleOut]:
    stmt = select(Puzzle)
    if barcode:
        stmt = stmt.where(Puzzle.barcode == service.normalize_barcode(barcode))
    elif q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Puzzle.brand.ilike(like),
                Puzzle.title.ilike(like),
                Puzzle.artist.ilike(like),
            )
        )
    else:
        return []
    stmt = stmt.order_by(Puzzle.title.asc()).limit(limit)
    return [PuzzleOut.model_validate(p) for p in (await session.execute(stmt)).scalars()]


@router.get(
    "/puzzles/{puzzle_id}",
    response_model=PuzzleOut,
    summary="Get one catalog puzzle",
)
async def get_puzzle(
    puzzle_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> PuzzleOut:
    puzzle = await service.get_puzzle(session, puzzle_id)
    if puzzle is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Puzzle not found")
    return PuzzleOut.model_validate(puzzle)
