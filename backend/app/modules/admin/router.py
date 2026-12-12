import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.admin import service
from app.modules.admin.schemas import AdminUserOut, AdminUserUpdate
from app.modules.auth.deps import current_superuser
from app.modules.auth.models import User

router = APIRouter(tags=["admin"])


@router.get(
    "/admin/users",
    response_model=list[AdminUserOut],
    summary="List every account (superuser)",
)
async def list_users(
    user: User = Depends(current_superuser),
    session: AsyncSession = Depends(get_session),
) -> list[AdminUserOut]:
    return await service.list_users(session)


@router.patch(
    "/admin/users/{user_id}",
    response_model=AdminUserOut,
    summary="Promote or demote an account (superuser)",
)
async def update_user(
    user_id: uuid.UUID,
    body: AdminUserUpdate,
    user: User = Depends(current_superuser),
    session: AsyncSession = Depends(get_session),
) -> AdminUserOut:
    return await service.set_superuser(session, user.id, user_id, body.is_superuser)
