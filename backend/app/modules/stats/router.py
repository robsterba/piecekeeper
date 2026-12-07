from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.deps import current_user
from app.modules.auth.models import User
from app.modules.completions.models import MODE_SPEED
from app.modules.stats import service
from app.modules.stats.schemas import SpeedStatsOut, StatsSummaryOut

router = APIRouter(tags=["stats"])


@router.get(
    "/stats/summary",
    response_model=StatsSummaryOut,
    summary="Aggregate stats for the current user's completions",
)
async def stats_summary(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> StatsSummaryOut:
    return await service.summary(session, user.id)


@router.get(
    "/stats/speed",
    response_model=SpeedStatsOut,
    summary="Speed-solve records, scatter points, and recent history",
)
async def speed_stats(
    modes: Annotated[
        str,
        Query(
            description=(
                "Comma-separated subset of: speed, competition. "
                "Default: speed. Casual completions are never included."
            )
        ),
    ] = MODE_SPEED,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> SpeedStatsOut:
    """Speed puzzling stats for the selected modes: competition results can be
    viewed on their own, or aggregated with speed runs, without casual
    completions skewing the numbers."""
    try:
        selected = service.parse_speed_modes(modes)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from None
    return await service.speed_summary(session, user.id, modes=selected)
