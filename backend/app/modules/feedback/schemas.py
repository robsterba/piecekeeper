import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class FeedbackCreate(BaseModel):
    kind: Literal["bug", "idea", "question"] = "idea"
    message: str = Field(min_length=1, max_length=2000)


class FeedbackAuthor(BaseModel):
    email: str
    display_name: str | None = None


class FeedbackOut(BaseModel):
    id: uuid.UUID
    kind: str
    message: str
    created_at: datetime
    user: FeedbackAuthor
