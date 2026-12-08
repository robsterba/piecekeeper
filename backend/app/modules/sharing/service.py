"""Sharing service: owner-scoped share links and their public read-only payloads.

Module boundary note (same documented exception as stats/completions): this
module reads the collection, catalog, completions and workspace tables
read-only to build share payloads; all authorization decisions live here.
"""

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import Puzzle
from app.modules.catalog.schemas import PuzzleOut
from app.modules.collection.models import CollectionItem, Tag, TagLink
from app.modules.completions.models import Completion
from app.modules.sharing.models import ShareLink
from app.modules.sharing.schemas import (
    SharedCollectionOut,
    SharedItemOut,
    SharedPayloadOut,
    SharedStatsOut,
    ShareOut,
)
from app.modules.stats import service as stats_service
from app.modules.workspace import service as workspace_service
from app.modules.workspace.models import Workspace


async def _workspace(session: AsyncSession, workspace_id: uuid.UUID) -> Workspace | None:
    return await session.get(Workspace, workspace_id)


async def create_share_link(
    session: AsyncSession, *, workspace_id: uuid.UUID, kind: str, user_id: uuid.UUID
) -> ShareLink:
    """Create a link. Owner role only: members 403, strangers 404 (never leak
    that a workspace exists)."""
    role = await workspace_service.get_membership_role(session, workspace_id, user_id)
    if role is None:
        raise LookupError("workspace not found")
    if role != "owner":
        raise PermissionError("only the workspace owner can create share links")

    workspace = await _workspace(session, workspace_id)
    if workspace is None:  # pragma: no cover - membership implies existence
        raise LookupError("workspace not found")
    share = ShareLink(
        token=secrets.token_urlsafe(32),
        workspace_id=workspace_id,
        kind=kind,
        created_by=user_id,
    )
    session.add(share)
    await session.commit()
    await session.refresh(share)
    return share


async def share_out(session: AsyncSession, share: ShareLink) -> ShareOut:
    workspace = await _workspace(session, share.workspace_id)
    return ShareOut(
        id=share.id,
        token=share.token,
        kind=share.kind,  # type: ignore[arg-type]
        workspace_id=share.workspace_id,
        workspace_name=workspace.name if workspace else "",
        created_at=share.created_at,
        revoked_at=share.revoked_at,
    )


async def list_share_links(session: AsyncSession, user_id: uuid.UUID) -> list[ShareOut]:
    """Links for workspaces the user owns (including revoked ones)."""
    workspace_ids = await workspace_service.list_workspace_ids(session, user_id)
    if not workspace_ids:
        return []
    stmt = (
        select(ShareLink)
        .where(ShareLink.workspace_id.in_(workspace_ids))
        .order_by(ShareLink.created_at.desc())
    )
    shares = (await session.execute(stmt)).scalars().all()
    return [await share_out(session, share) for share in shares]


async def revoke_share_link(session: AsyncSession, token: str, user_id: uuid.UUID) -> None:
    """Revoke by token. Raises LookupError (unknown token, or the caller has no
    membership — 404 either way) or PermissionError (member, not owner)."""
    share = await _active_link(session, token)
    if share is None:
        raise LookupError("share link not found")
    role = await workspace_service.get_membership_role(session, share.workspace_id, user_id)
    if role is None:
        raise LookupError("share link not found")
    if role != "owner":
        raise PermissionError("only the workspace owner can revoke share links")
    share.revoked_at = datetime.now(UTC)
    session.add(share)
    await session.commit()


async def _active_link(session: AsyncSession, token: str) -> ShareLink | None:
    """Resolve a token to a live (unrevoked) link, or None."""
    share = (
        await session.execute(select(ShareLink).where(ShareLink.token == token))
    ).scalar_one_or_none()
    if share is None or share.revoked_at is not None:
        return None
    return share


async def get_shared_payload(session: AsyncSession, token: str) -> SharedPayloadOut:
    """Public read-only payload for a share link (no auth; revoked/unknown 404)."""
    share = await _active_link(session, token)
    if share is None:
        raise LookupError("share link not found")
    workspace = await _workspace(session, share.workspace_id)
    if workspace is None:  # pragma: no cover - FK CASCADE removes links first
        raise LookupError("share link not found")
    if share.kind == "collection":
        collection = await _collection_payload(session, share.workspace_id)
        return SharedPayloadOut(
            kind="collection",
            workspace_name=workspace.name,
            collection=collection,
        )
    # Household (v0.8.0): a public stats link exposes the link creator's
    # completions only — a workspace aggregate would leak every member's
    # data. A NULL creator (account deleted; rows cascaded) leaves nothing
    # to scope, so the aggregate stays honest and empty of attributions.
    summary = await stats_service.summary_for_workspaces(
        session, [share.workspace_id], completion_user_id=share.created_by
    )
    return SharedPayloadOut(
        kind="stats",
        workspace_name=workspace.name,
        stats=SharedStatsOut(summary=summary),
    )


async def _collection_payload(
    session: AsyncSession, workspace_id: uuid.UUID
) -> SharedCollectionOut:
    """Read-only collection listing: puzzle facts + status + tags + completion
    count. Personal fields (notes, borrower, storage location, …) never leave."""
    stmt = (
        select(CollectionItem, Puzzle, func.count(Completion.id))
        .join(Puzzle, Puzzle.id == CollectionItem.puzzle_id)
        .outerjoin(Completion, Completion.item_id == CollectionItem.id)
        .where(CollectionItem.workspace_id == workspace_id)
        .group_by(CollectionItem.id, Puzzle.id)
        .order_by(CollectionItem.created_at.desc())
    )
    rows = (await session.execute(stmt)).all()

    tag_stmt = (
        select(TagLink.item_id, Tag.name)
        .join(Tag, Tag.id == TagLink.tag_id)
        .where(Tag.workspace_id == workspace_id)
    )
    tags_by_item: dict[uuid.UUID, list[str]] = {}
    for item_id, name in (await session.execute(tag_stmt)).all():
        tags_by_item.setdefault(item_id, []).append(name)

    items = [
        SharedItemOut(
            id=item.id,
            status=item.status,
            tags=sorted(tags_by_item.get(item.id, [])),
            completions_count=completions,
            created_at=item.created_at,
            puzzle=PuzzleOut.model_validate(puzzle),
        )
        for item, puzzle, completions in rows
    ]
    return SharedCollectionOut(items=items, total=len(items))
