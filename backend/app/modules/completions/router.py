import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.deps import current_user
from app.modules.auth.models import User
from app.modules.completions import service
from app.modules.completions.schemas import CompletionCreate, CompletionOut

router = APIRouter(tags=["completions"])


@router.post(
    "/completions",
    response_model=CompletionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Log a completion on a puzzle in the current user's collection",
)
async def log_completion(
    body: CompletionCreate,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> CompletionOut:
    try:
        completion, piece_count = await service.log_completion(session, user.id, body)
    except service.CompletionNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Item not found") from None
    except service.ItemNotCompletable:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Wishlist and traded-away items cannot have completions",
        ) from None
    return _out(completion, piece_count)


@router.get(
    "/completions",
    response_model=list[CompletionOut],
    summary="List the current user's completions, optionally filtered by item",
)
async def list_completions(
    item_id: uuid.UUID | None = None,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[CompletionOut]:
    rows = await service.list_completions(session, user.id, item_id=item_id)
    return [_out(completion, puzzle.piece_count) for completion, puzzle in rows]


@router.delete(
    "/completions/{completion_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a completion",
)
async def delete_completion(
    completion_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    try:
        await service.delete_completion(session, completion_id, user.id)
    except service.CompletionNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Completion not found") from None
    return None


def _out(completion, piece_count: int) -> CompletionOut:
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
        pieces_per_minute=service.pieces_per_minute(
            completion.active_seconds, piece_count
        ),
    )
