import uuid
from datetime import datetime

from fastapi_users import schemas
from pydantic import BaseModel, EmailStr, Field


class UserRead(schemas.BaseUser[uuid.UUID]):
    created_at: datetime
    display_name: str | None = None


class UserCreate(schemas.BaseUserCreate):
    invite_token: str | None = None
    # Optional at registration; read paths fall back to the email local-part.
    display_name: str | None = Field(default=None, max_length=80)

    def create_update_dict(self):
        return self.model_dump(
            exclude_unset=True,
            exclude={
                "id",
                "is_superuser",
                "is_active",
                "is_verified",
                "oauth_accounts",
                "invite_token",
            },
        )


class UserUpdate(schemas.BaseUserUpdate):
    display_name: str | None = Field(default=None, max_length=80)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
