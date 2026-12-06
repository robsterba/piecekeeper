from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.deps import current_user
from app.modules.auth.models import User
from app.modules.recommendations import service
from app.modules.recommendations.schemas import RecommendationsOut

router = APIRouter(tags=["recommendations"])


@router.get(
    "/recommendations",
    response_model=RecommendationsOut,
    summary="Ranked what-to-build-next ideas from wishlist and shelf (plan §12 Phase 5)",
)
async def get_recommendations(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    limit: int = Query(default=6, ge=1, le=20),
) -> RecommendationsOut:
    return await service.recommendations(session, user.id, limit=limit)
