import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.deps import current_user
from app.modules.auth.models import User
from app.modules.completions import service as completions_service
from app.modules.completions.schemas import CompletionOut
from app.modules.timers import service
from app.modules.timers.schemas import StoppedTimerOut, TimerCreate, TimerOut, TimerStop

router = APIRouter(tags=["timers"])


@router.post(
    "/timers",
    response_model=TimerOut,
    status_code=status.HTTP_201_CREATED,
    summary="Start a speed-solve timer on a collection item (one active per user)",
)
async def start_timer(
    body: TimerCreate,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> TimerOut:
    try:
        timer = await service.start_timer(session, user.id, body.item_id)
    except service.TimerNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Item not found") from None
    except service.TimerAlreadyActive:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="A timer is already active") from None
    except service.ItemNotTimable:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Wishlist and traded-away items cannot be timed",
        ) from None
    return await service.timer_out(session, timer)


@router.get(
    "/timers/active",
    response_model=TimerOut,
    summary="The current user's active timer (404 when none is running)",
)
async def get_active_timer(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> TimerOut:
    timer = await service.get_active_timer(session, user.id)
    if timer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No active timer")
    return await service.timer_out(session, timer)


@router.post(
    "/timers/{timer_id}/pause",
    response_model=TimerOut,
    summary="Pause the running timer (paused intervals never count)",
)
async def pause_timer(
    timer_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> TimerOut:
    try:
        timer = await service.pause_timer(session, user.id, timer_id)
    except service.TimerNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Timer not found") from None
    except service.TimerStateError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from None
    return await service.timer_out(session, timer)


@router.post(
    "/timers/{timer_id}/resume",
    response_model=TimerOut,
    summary="Resume the paused timer",
)
async def resume_timer(
    timer_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> TimerOut:
    try:
        timer = await service.resume_timer(session, user.id, timer_id)
    except service.TimerNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Timer not found") from None
    except service.TimerStateError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from None
    return await service.timer_out(session, timer)


@router.post(
    "/timers/{timer_id}/stop",
    response_model=StoppedTimerOut,
    summary="Stop the timer and log its completion (speed or competition)",
)
async def stop_timer(
    timer_id: uuid.UUID,
    body: TimerStop,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> StoppedTimerOut:
    try:
        _timer, completion, piece_count = await service.stop_timer(
            session,
            user.id,
            timer_id,
            mode=body.mode,
            group_size=body.group_size,
            notes=body.notes,
        )
    except service.TimerNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Timer not found") from None
    except service.TimerStateError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from None
    except completions_service.ItemNotCompletable:
        # The item's status changed mid-solve (e.g. moved to wishlist).
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Item can no longer have completions",
        ) from None
    return StoppedTimerOut(completion=_completion_out(completion, piece_count))


@router.delete(
    "/timers/{timer_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Discard the timer without logging a completion",
)
async def discard_timer(
    timer_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    try:
        await service.discard_timer(session, user.id, timer_id)
    except service.TimerNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Timer not found") from None
    except service.TimerStateError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from None
    return None


def _completion_out(completion, piece_count: int) -> CompletionOut:
    return CompletionOut(
        id=completion.id,
        item_id=completion.item_id,
        user_id=completion.user_id,
        finished_at=completion.finished_at,
        active_seconds=completion.active_seconds,
        mode=completion.mode,
        group_size=completion.group_size,
        notes=completion.notes,
        created_at=completion.created_at,
        piece_count=piece_count,
        pieces_per_minute=completions_service.pieces_per_minute(
            completion.active_seconds, piece_count
        ),
    )
