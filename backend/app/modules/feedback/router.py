import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.deps import current_superuser, current_user
from app.modules.auth.models import User
from app.modules.feedback import service
from app.modules.feedback.schemas import FeedbackCreate, FeedbackOut

router = APIRouter(tags=["feedback"])


@router.post(
    "/feedback",
    response_model=FeedbackOut,
    status_code=status.HTTP_201_CREATED,
    summary="Submit feedback or a suggestion",
)
async def submit_feedback(
    body: FeedbackCreate,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> FeedbackOut:
    """Any signed-in puzzler can send feedback; it stays on the instance."""
    return await service.create(session, user.id, body.kind, body.message)


@router.get(
    "/feedback",
    response_model=list[FeedbackOut],
    summary="List submitted feedback (superuser)",
)
async def list_feedback(
    user: User = Depends(current_superuser),
    session: AsyncSession = Depends(get_session),
) -> list[FeedbackOut]:
    return await service.list_all(session)


@router.delete(
    "/feedback/{feedback_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a feedback entry (superuser)",
)
async def delete_feedback(
    feedback_id: uuid.UUID,
    user: User = Depends(current_superuser),
    session: AsyncSession = Depends(get_session),
) -> Response:
    if not await service.delete(session, feedback_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="FEEDBACK_NOT_FOUND")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
