import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    is_personal: bool
    created_at: datetime
    role: str
    member_count: int


class InviteCreate(BaseModel):
    workspace_id: uuid.UUID
    role: str = "member"
    expires_in_days: int = Field(default=14, ge=1, le=90)


class InviteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    role: str
    created_at: datetime
    expires_at: datetime | None
    used_at: datetime | None


class InviteCreated(InviteOut):
    """Create response includes the raw token exactly once; only its hash is stored."""

    token: str
