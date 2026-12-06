"""Sharing router: owner-scoped link management plus the public read-only
share endpoint (no auth, plan §12: "share link works logged-out")."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.deps import current_user
from app.modules.auth.models import User
from app.modules.sharing import service
from app.modules.sharing.schemas import ShareCreate, SharedPayloadOut, ShareOut

router = APIRouter(prefix="/share", tags=["sharing"])


@router.post(
    "",
    response_model=ShareOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a public read-only share link (owner only)",
)
async def create_share(
    body: ShareCreate,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> ShareOut:
    try:
        share = await service.create_share_link(
            session,
            workspace_id=body.workspace_id,
            kind=body.kind,
            user_id=user.id,
        )
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Workspace not found") from exc
    except PermissionError as exc:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Only the workspace owner can create share links",
        ) from exc
    return await service.share_out(session, share)


@router.get(
    "",
    response_model=list[ShareOut],
    summary="List share links for workspaces you own",
)
async def list_shares(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ShareOut]:
    return await service.list_share_links(session, user.id)


@router.delete(
    "/{token}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke a share link (owner only)",
)
async def revoke_share(
    token: str,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    try:
        await service.revoke_share_link(session, token, user.id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Share link not found") from exc
    except PermissionError as exc:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Only the workspace owner can revoke share links",
        ) from exc


@router.get(
    "/{token}",
    response_model=SharedPayloadOut,
    summary="Public read-only share payload (no auth; unknown or revoked links 404)",
)
async def get_share(
    token: str,
    session: AsyncSession = Depends(get_session),
) -> SharedPayloadOut:
    try:
        return await service.get_shared_payload(session, token)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Share link not found") from exc
