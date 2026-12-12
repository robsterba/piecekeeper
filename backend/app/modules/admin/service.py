import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.schemas import AdminUserOut
from app.modules.auth.models import User


async def list_users(session: AsyncSession) -> list[AdminUserOut]:
    """Every account, oldest first — the instance owner anchored at the top."""
    users = (await session.execute(select(User).order_by(User.created_at.asc()))).scalars().all()
    return [_out(user) for user in users]


async def set_superuser(
    session: AsyncSession, actor_id: uuid.UUID, target_id: uuid.UUID, is_superuser: bool
) -> AdminUserOut:
    """Promote or demote an account. Two guards keep the instance sane:
    the last superuser cannot be demoted (otherwise an instance could end
    up with no admin at all), and nobody flips their own flag. The
    last-superuser check runs first so its clearer error wins when both
    apply."""
    target = await session.get(User, target_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="USER_NOT_FOUND")
    if target.is_superuser and not is_superuser:
        superuser_count = (
            await session.execute(
                # fastapi-users types is_superuser as a plain bool (see the
                # id redeclaration story in the User model), so mypy needs a
                # targeted ignore for the column expression.
                select(func.count()).select_from(User).where(User.is_superuser.is_(True))  # type: ignore[attr-defined]
            )
        ).scalar_one()
        if superuser_count <= 1:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="ADMIN_LAST_SUPERUSER")
    if target.id == actor_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="ADMIN_SELF_MODIFICATION")
    target.is_superuser = is_superuser
    await session.commit()
    await session.refresh(target)
    return _out(target)


def _out(user: User) -> AdminUserOut:
    return AdminUserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        is_superuser=user.is_superuser,
        is_active=user.is_active,
        created_at=user.created_at,
    )
