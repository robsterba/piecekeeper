import uuid
from datetime import UTC

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User
from app.modules.feedback.models import Feedback
from app.modules.feedback.schemas import FeedbackAuthor, FeedbackOut


async def create(session: AsyncSession, user_id: uuid.UUID, kind: str, message: str) -> FeedbackOut:
    feedback = Feedback(user_id=user_id, kind=kind, message=message)
    session.add(feedback)
    await session.commit()
    await session.refresh(feedback)
    user = await session.get(User, user_id)
    return _out(feedback, user.email if user else None, user.display_name if user else None)


async def list_all(session: AsyncSession, limit: int = 200) -> list[FeedbackOut]:
    """Newest first, capped — the admin review queue in Settings."""
    pairs = (
        await session.execute(
            select(Feedback, User)
            .join(User, Feedback.user_id == User.id)
            .order_by(Feedback.created_at.desc())
            .limit(limit)
        )
    ).all()
    return [_out(feedback, user.email, user.display_name) for feedback, user in pairs]


async def delete(session: AsyncSession, feedback_id: uuid.UUID) -> bool:
    feedback = await session.get(Feedback, feedback_id)
    if feedback is None:
        return False
    await session.delete(feedback)
    await session.commit()
    return True


def _out(feedback: Feedback, email: str | None, display_name: str | None) -> FeedbackOut:
    return FeedbackOut(
        id=feedback.id,
        kind=feedback.kind,
        message=feedback.message,
        created_at=feedback.created_at.astimezone(UTC),
        user=FeedbackAuthor(email=email or "", display_name=display_name),
    )
