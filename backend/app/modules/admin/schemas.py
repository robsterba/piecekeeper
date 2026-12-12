import uuid
from datetime import datetime

from pydantic import BaseModel


class AdminUserOut(BaseModel):
    """What the accounts list shows: identity plus the admin flag."""

    id: uuid.UUID
    email: str
    display_name: str | None = None
    is_superuser: bool
    is_active: bool
    created_at: datetime


class AdminUserUpdate(BaseModel):
    is_superuser: bool
