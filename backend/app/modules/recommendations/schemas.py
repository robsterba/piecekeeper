"""Recommendations schemas (plan §12 Phase 5, §14 monetization hooks)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.modules.catalog.schemas import PuzzleOut


class NarrativeOut(BaseModel):
    """The cached LLM narrative, when one has been generated."""

    model_config = ConfigDict(from_attributes=True)

    text: str
    model: str
    computed_at: datetime


class RecommendationOut(BaseModel):
    """One ranked what-to-build-next suggestion.

    The ``sponsored`` (default false) and ``source`` fields are the §14
    monetization hooks: a future sponsored slot is a ranking/config change,
    never a contract break for existing clients.
    """

    item_id: uuid.UUID
    status: str
    puzzle: PuzzleOut
    score: float
    reason: str
    sponsored: bool = False
    source: Literal["heuristic", "sponsored"] = "heuristic"


class RecommendationsOut(BaseModel):
    items: list[RecommendationOut] = []
    narrative: NarrativeOut | None = None
