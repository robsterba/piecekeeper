import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.media_tokens import verify_photo_signature
from app.modules.auth.deps import current_user
from app.modules.auth.models import User
from app.modules.completions import service
from app.modules.completions.schemas import CompletionCreate, CompletionOut, PhotoOut
from app.modules.workspace import service as workspace_service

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
    return _out(completion, piece_count, workspace_service.member_label(user))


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
    return [_out(completion, puzzle.piece_count, label) for completion, puzzle, label in rows]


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


def _out(completion, piece_count: int, user_display_name: str = "") -> CompletionOut:
    return CompletionOut(
        id=completion.id,
        item_id=completion.item_id,
        user_id=completion.user_id,
        user_display_name=user_display_name,
        finished_at=completion.finished_at,
        active_seconds=completion.active_seconds,
        mode=completion.mode,
        group_size=completion.group_size,
        notes=completion.notes,
        created_at=completion.created_at,
        piece_count=piece_count,
        pieces_per_minute=service.pieces_per_minute(completion.active_seconds, piece_count),
    )


@router.post(
    "/completions/{completion_id}/photos",
    response_model=PhotoOut,
    status_code=status.HTTP_201_CREATED,
    summary="Attach a photo to a completion (EXIF stripped at ingest)",
)
async def upload_photo(
    completion_id: uuid.UUID,
    file: Annotated[UploadFile, File(description="Image upload (jpeg/png/webp/heic)")],
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> PhotoOut:
    data = await file.read()
    try:
        photo = await service.ingest_photo(session, user.id, completion_id, data)
    except service.CompletionNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Completion not found") from None
    except service.PhotoTooLarge:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Photo too large"
        ) from None
    except service.PhotoInvalid:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Upload is not a decodable image"
        ) from None
    return service.photo_out(photo)


@router.get(
    "/completions/{completion_id}/photos",
    response_model=list[PhotoOut],
    summary="List a completion's photos (signed URLs)",
)
async def list_photos(
    completion_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[PhotoOut]:
    try:
        photos = await service.list_photos(session, user.id, completion_id)
    except service.CompletionNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Completion not found") from None
    return [service.photo_out(p) for p in photos]


@router.get(
    "/media/photos/{photo_id}",
    response_class=Response,
    summary="Serve a photo variant by expiring signature (no bearer token needed)",
)
async def serve_photo(
    photo_id: uuid.UUID,
    variant: Annotated[str, Query(pattern="^(original|web|thumb)$")] = service.VARIANT_ORIGINAL,
    exp: int = Query(...),
    sig: str = Query(...),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Signed-URL serving keeps local volume and future S3 identical (§8)."""
    if not verify_photo_signature(str(photo_id), exp, sig):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Invalid or expired signature")
    photo = await service.get_photo(session, photo_id)
    data = await service.read_photo_variant(photo, variant) if photo else None
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Photo not found")
    return Response(
        content=data,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=3600"},
    )
