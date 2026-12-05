import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CompletionMode = Literal["casual", "speed", "competition"]


class CompletionCreate(BaseModel):
    item_id: uuid.UUID
    finished_at: date
    active_seconds: int = Field(ge=0, description="Pause-aware solve time in seconds")
    mode: CompletionMode = "casual"
    group_size: int = Field(default=1, ge=1, le=100)
    notes: str | None = None


class CompletionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_id: uuid.UUID
    user_id: uuid.UUID
    finished_at: date
    active_seconds: int
    mode: str
    group_size: int
    notes: str | None
    created_at: datetime
    piece_count: int
    pieces_per_minute: float


class PhotoOut(BaseModel):
    """Photo metadata plus signed media URLs (plan §8: signed-URL serving)."""

    id: uuid.UUID
    completion_id: uuid.UUID
    width: int
    height: int
    created_at: datetime
    url: str
    web_url: str
    thumb_url: str
