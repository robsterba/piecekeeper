import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session_factory
from app.core.events import bus
from app.modules.auth.models import User
from app.modules.workspace.models import (
    ROLE_OWNER,
    Invite,
    Membership,
    Workspace,
)


@dataclass(frozen=True)
class InviteInfo:
    """Invite data passed across module boundaries without leaking ORM objects."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    role: str


class InviteInvalid(Exception):
    """The token is unknown, already used, or expired."""


class AlreadyMember(Exception):
    """The user is already a member of the invite's workspace."""


class OwnerCannotLeave(Exception):
    """The owner cannot leave their workspace (deletion is not supported)."""


def member_label(user: User) -> str:
    """Human-friendly name for chips and member lists: display name when set,
    otherwise the email local-part."""
    return (user.display_name or user.email.split("@", 1)[0]).strip()


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def create_workspace(
    session: AsyncSession,
    name: str,
    owner_id: uuid.UUID,
    is_personal: bool = False,
) -> Workspace:
    workspace = Workspace(name=name, is_personal=is_personal, created_by=owner_id)
    session.add(workspace)
    await session.flush()
    session.add(Membership(workspace_id=workspace.id, user_id=owner_id, role=ROLE_OWNER))
    await session.commit()
    await session.refresh(workspace)
    return workspace


async def ensure_personal_workspace(
    session: AsyncSession, user_id: uuid.UUID, name_hint: str
) -> Workspace:
    """Every user has a personal workspace; create it lazily if missing.

    The user's personal workspace is the one created *for them* (created_by),
    not any personal workspace they were invited into. The registration event
    normally creates it; this self-heals if that transaction failed after the
    user row committed.
    """
    stmt = (
        select(Workspace)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(
            Membership.user_id == user_id,
            Workspace.is_personal.is_(True),
            Workspace.created_by == user_id,
        )
    )
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        return existing
    return await create_workspace(
        session,
        name=f"{name_hint}'s Collection",
        owner_id=user_id,
        is_personal=True,
    )


async def list_workspaces(
    session: AsyncSession, user_id: uuid.UUID
) -> list[tuple[Workspace, str, int]]:
    """Workspaces the user belongs to, with their role and member count.

    Scoping root: rows without a membership for this user are never returned.
    """
    stmt = (
        select(Workspace, Membership.role)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == user_id)
        .order_by(Workspace.created_at)
    )
    rows = (await session.execute(stmt)).all()

    counts_stmt = select(Membership.workspace_id, func.count().label("member_count")).group_by(
        Membership.workspace_id
    )
    counts = {
        workspace_id: count for workspace_id, count in (await session.execute(counts_stmt)).all()
    }
    return [(workspace, role, counts.get(workspace.id, 1)) for workspace, role in rows]


async def get_membership_role(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> str | None:
    stmt = select(Membership.role).where(
        Membership.workspace_id == workspace_id,
        Membership.user_id == user_id,
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def list_workspace_ids(session: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    """Service interface for other modules: workspaces this user may see at all."""
    stmt = select(Membership.workspace_id).where(Membership.user_id == user_id)
    return list((await session.execute(stmt)).scalars().all())


# ---- Household (v0.8.0: shared collection, private completions) --------------


async def list_members(
    session: AsyncSession, workspace_id: uuid.UUID
) -> list[tuple[Membership, User]]:
    """Current members with their user rows (for member lists and chips)."""
    stmt = (
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.workspace_id == workspace_id)
        .order_by(Membership.created_at, User.email)
    )
    return [(membership, user) for membership, user in (await session.execute(stmt)).all()]


async def shared_stats_user_ids(session: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    """Members (other than the requester) whose completions, times, stats, and
    speed data are visible to them: any shared workspace where that member's
    membership has ``share_stats`` on. Private by default."""
    workspace_ids = await list_workspace_ids(session, user_id)
    if not workspace_ids:
        return []
    stmt = select(Membership.user_id).where(
        Membership.workspace_id.in_(workspace_ids),
        Membership.share_stats.is_(True),
        Membership.user_id != user_id,
    )
    return list((await session.execute(stmt)).scalars().all())


async def shared_stats_workspace_ids(
    session: AsyncSession, requester_id: uuid.UUID, target_id: uuid.UUID
) -> list[uuid.UUID]:
    """Workspaces where requester may view target's stats: both are members
    and target's membership has ``share_stats`` on. Empty = not shared."""
    my_ids = await list_workspace_ids(session, requester_id)
    if not my_ids:
        return []
    stmt = select(Membership.workspace_id).where(
        Membership.user_id == target_id,
        Membership.share_stats.is_(True),
        Membership.workspace_id.in_(my_ids),
    )
    return list((await session.execute(stmt)).scalars().all())


async def list_memberships(session: AsyncSession, user_id: uuid.UUID) -> list[Membership]:
    """All of the user's own membership rows (for viewer-relative flags)."""
    stmt = select(Membership).where(Membership.user_id == user_id)
    return list((await session.execute(stmt)).scalars().all())


async def get_membership(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> Membership | None:
    stmt = select(Membership).where(
        Membership.workspace_id == workspace_id,
        Membership.user_id == user_id,
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def set_share_stats(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID, value: bool
) -> Membership | None:
    """Toggle the caller's own stats-sharing flag; None when not a member."""
    membership = await get_membership(session, workspace_id, user_id)
    if membership is None:
        return None
    membership.share_stats = value
    await session.commit()
    await session.refresh(membership)
    return membership


async def leave_workspace(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    """Remove the caller's own membership. Owners cannot leave (workspace
    deletion/transfer is out of scope); their items and completions keep their
    user_id attribution, so rejoining restores the household indicator."""
    membership = await get_membership(session, workspace_id, user_id)
    if membership is None:
        raise LookupError("membership not found")
    if membership.role == ROLE_OWNER:
        raise OwnerCannotLeave("The workspace owner cannot leave")
    await session.delete(membership)
    await session.commit()


async def accept_invite(session: AsyncSession, raw_token: str, user_id: uuid.UUID) -> Membership:
    """Join flow for existing users: validate the invite, create the
    membership, and mark the invite used. Mirrors the registration path's
    invite handling (user.registered event) so both paths agree."""
    invite = await validate_invite_token(session, raw_token)
    if invite is None:
        raise InviteInvalid()
    if await get_membership(session, invite.workspace_id, user_id) is not None:
        raise AlreadyMember()
    membership = Membership(
        workspace_id=invite.workspace_id,
        user_id=user_id,
        role=invite.role,
    )
    session.add(membership)
    invite_row = await session.get(Invite, invite.id)
    if invite_row is not None:  # pragma: no cover - validated moments ago
        invite_row.used_at = datetime.now(UTC)
        invite_row.used_by = user_id
    await session.commit()
    await session.refresh(membership)
    return membership


async def create_invite(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    role: str,
    created_by: uuid.UUID,
    expires_in_days: int,
) -> tuple[Invite, str]:
    raw = secrets.token_urlsafe(32)
    invite = Invite(
        workspace_id=workspace_id,
        role=role,
        token_hash=hash_token(raw),
        created_by=created_by,
        expires_at=datetime.now(UTC) + timedelta(days=expires_in_days),
    )
    session.add(invite)
    await session.commit()
    await session.refresh(invite)
    return invite, raw


async def validate_invite_token(session: AsyncSession, raw: str) -> InviteInfo | None:
    """Service interface used by the auth module during registration."""
    invite = (
        await session.execute(select(Invite).where(Invite.token_hash == hash_token(raw)))
    ).scalar_one_or_none()
    if invite is None or invite.used_at is not None:
        return None
    if invite.expires_at is not None and invite.expires_at < datetime.now(UTC):
        return None
    return InviteInfo(id=invite.id, workspace_id=invite.workspace_id, role=invite.role)


async def list_invites(session: AsyncSession, workspace_id: uuid.UUID) -> list[Invite]:
    stmt = (
        select(Invite).where(Invite.workspace_id == workspace_id).order_by(Invite.created_at.desc())
    )
    return list((await session.execute(stmt)).scalars().all())


async def revoke_invite(session: AsyncSession, invite_id: uuid.UUID) -> bool:
    invite = await session.get(Invite, invite_id)
    if invite is None:
        return False
    await session.delete(invite)
    await session.commit()
    return True


async def handle_user_registered(payload: dict) -> None:
    """Event handler: user.registered -> personal workspace (+ invited membership).

    Runs on its own session after the user row has committed.
    """
    user_id = uuid.UUID(payload["user_id"])
    name_hint = payload.get("email", "puzzler").split("@", 1)[0] or "puzzler"
    async with get_session_factory()() as session:
        await ensure_personal_workspace(session, user_id, name_hint)
        invite_id = payload.get("invite_id")
        if invite_id:
            invite = await session.get(Invite, uuid.UUID(invite_id))
            if invite is not None and invite.used_at is None:
                invite.used_at = datetime.now(UTC)
                invite.used_by = user_id
                session.add(
                    Membership(
                        workspace_id=invite.workspace_id,
                        user_id=user_id,
                        role=invite.role,
                    )
                )
        await session.commit()


bus.subscribe("user.registered", handle_user_registered)
