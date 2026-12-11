import uuid

from fastapi import HTTPException, Request, status
from fastapi_users import exceptions, schemas
from fastapi_users.manager import BaseUserManager, UUIDIDMixin
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.events import bus
from app.modules.auth.models import User
from app.modules.workspace import service as workspace_service

MIN_PASSWORD_LENGTH = 8


class UserManager(UUIDIDMixin, BaseUserManager[User, uuid.UUID]):
    """User lifecycle with PieceKeeper's registration rules.

    The very first registration on a fresh database bootstraps the instance
    owner (superuser) in both modes. Afterwards REGISTRATION_MODE decides who
    may join: "open" (default) lets anyone register — an invite token is then
    optional and, when supplied, joins the new user to the inviter's family
    catalog immediately. "invite" requires a valid token for every sign-up
    (a closed instance).
    """

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        settings = get_settings()
        self.reset_password_token_secret = settings.jwt_secret
        self.verification_token_secret = settings.jwt_secret
        self._invite_id: uuid.UUID | None = None
        self._is_bootstrap = False

    async def validate_password(self, password: str, user: schemas.BaseUserCreate | User) -> None:
        if len(password) < MIN_PASSWORD_LENGTH:
            raise exceptions.InvalidPasswordException(
                reason=f"Password must be at least {MIN_PASSWORD_LENGTH} characters"
            )

    async def create(
        self,
        user_create: schemas.BaseUserCreate,
        safe: bool = False,
        request: Request | None = None,
    ) -> User:
        settings = get_settings()
        # fastapi-users' SQLAlchemy implementation carries the session; the
        # BaseUserDatabase protocol mypy sees does not declare it.
        session: AsyncSession = self.user_db.session  # type: ignore[attr-defined]
        invite_token = getattr(user_create, "invite_token", None)

        invite = None
        if invite_token:
            invite = await workspace_service.validate_invite_token(session, invite_token)
            if invite is None:
                raise HTTPException(
                    status.HTTP_403_FORBIDDEN,
                    detail="REGISTRATION_INVITE_INVALID",
                )
            self._invite_id = invite.id

        user_count = (await session.execute(select(func.count()).select_from(User))).scalar_one()
        if user_count == 0:
            self._is_bootstrap = True
        elif settings.registration_mode == "invite" and invite is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="REGISTRATION_INVITE_REQUIRED",
            )

        user = await super().create(user_create, safe=safe, request=request)
        if self._is_bootstrap:
            user = await self.user_db.update(user, {"is_superuser": True})
        return user

    async def on_after_register(self, user: User, request: Request | None = None) -> None:
        await bus.publish(
            "user.registered",
            {
                "user_id": str(user.id),
                "email": user.email,
                "invite_id": str(self._invite_id) if self._invite_id else None,
            },
        )
