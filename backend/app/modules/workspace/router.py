import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.deps import current_user
from app.modules.auth.models import User
from app.modules.workspace import service
from app.modules.workspace.models import Invite
from app.modules.workspace.schemas import (
    InviteCreate,
    InviteCreated,
    InviteOut,
    WorkspaceOut,
)

router = APIRouter(tags=["workspaces"])


@router.get(
    "/workspaces",
    response_model=list[WorkspaceOut],
    summary="List the current user's workspaces (with role and member count)",
)
async def list_my_workspaces(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[WorkspaceOut]:
    await service.ensure_personal_workspace(session, user.id, user.email.split("@", 1)[0])
    rows = await service.list_workspaces(session, user.id)
    return [
        WorkspaceOut(
            id=workspace.id,
            name=workspace.name,
            # Viewer-relative: "my personal workspace", not one I was invited into.
            is_personal=workspace.is_personal and workspace.created_by == user.id,
            created_at=workspace.created_at,
            role=role,
            member_count=member_count,
        )
        for workspace, role, member_count in rows
    ]


@router.post(
    "/invites",
    response_model=InviteCreated,
    status_code=status.HTTP_201_CREATED,
    summary="Create a workspace invite (owner or superuser)",
)
async def create_invite(
    body: InviteCreate,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> InviteCreated:
    if not await _can_manage(session, body.workspace_id, user):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Only the workspace owner can create invites",
        )
    if body.role != "member":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invites can only grant the member role",
        )
    invite, raw = await service.create_invite(
        session, body.workspace_id, body.role, user.id, body.expires_in_days
    )
    return InviteCreated(
        id=invite.id,
        workspace_id=invite.workspace_id,
        role=invite.role,
        created_at=invite.created_at,
        expires_at=invite.expires_at,
        used_at=invite.used_at,
        token=raw,
    )


@router.get(
    "/invites",
    response_model=list[InviteOut],
    summary="List invites for a workspace (owner or superuser)",
)
async def list_invites(
    workspace_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[InviteOut]:
    if not await _can_manage(session, workspace_id, user):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Only the workspace owner can list invites",
        )
    invites = await service.list_invites(session, workspace_id)
    return [InviteOut.model_validate(invite) for invite in invites]


@router.delete(
    "/invites/{invite_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke (delete) an invite (owner or superuser)",
)
async def revoke_invite(
    invite_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    invite = await session.get(Invite, invite_id)
    if invite is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Invite not found")
    if not await _can_manage(session, invite.workspace_id, user):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Only the workspace owner can revoke invites",
        )
    await service.revoke_invite(session, invite_id)
    return None


async def _can_manage(session: AsyncSession, workspace_id: uuid.UUID, user: User) -> bool:
    if user.is_superuser:
        return True
    role = await service.get_membership_role(session, workspace_id, user.id)
    return role == "owner"
