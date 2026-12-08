import uuid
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
    user_id: Annotated[
        uuid.UUID | None,
        Query(
            description=(
                "View another member's stats instead: allowed only in workspaces "
                "where their share_stats is on"
            )
        ),
    ] = None,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Household (v0.8.0): the default view is your own completions only — a
    spouse's solves never leak in. ``user_id`` views a member who switched
    share_stats on; anything else is 403."""
    if user_id is None:
        return await service.summary(session, user.id)
    if user_id == user.id:
        return await service.summary(session, user.id)
    try:
        return await service.shared_summary(session, user.id, user_id)
    except service.StatsNotShared:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="That member keeps their stats private",
        ) from None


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
    user_id: Annotated[
        uuid.UUID | None,
        Query(description="View another member's speed stats (share_stats required)"),
    ] = None,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Speed puzzling stats for the selected modes: competition results can be
    viewed on their own, or aggregated with speed runs, without casual
    completions skewing the numbers. Household (v0.8.0): your completions by
    default; ``user_id`` views a member who switched share_stats on."""
    try:
        selected = service.parse_speed_modes(modes)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from None
    if user_id is None or user_id == user.id:
        return await service.speed_summary(session, user.id, modes=selected)
    try:
        return await service.shared_speed_summary(session, user.id, user_id, modes=selected)
    except service.StatsNotShared:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="That member keeps their stats private",
        ) from None
