from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.deps import current_user
from app.modules.auth.models import User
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
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> SpeedStatsOut:
    return await service.speed_summary(session, user.id)
