import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.completions.schemas import CompletionOut


class TimerCreate(BaseModel):
    item_id: uuid.UUID


class TimerOut(BaseModel):
    """Timer state as of "now" (server-computed active seconds)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_id: uuid.UUID
    item_title: str
    piece_count: int
    status: str
    active_seconds: int
    started_at: datetime
    created_at: datetime


TimerMode = Literal["speed", "competition"]


class TimerStop(BaseModel):
    """Tag the session while stopping it: a competition solve is tracked
    separately from plain speed runs on the speed dashboard."""

    mode: TimerMode = "speed"
    group_size: int = Field(default=1, ge=1, le=100)
    notes: str | None = None


class StoppedTimerOut(BaseModel):
    """Result of stopping a timer: the speed-mode completion it produced."""

    completion: CompletionOut
