import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PuzzleCreate(BaseModel):
    """Manual catalog entry fields (inline on the add-item form)."""

    barcode: str | None = Field(default=None, max_length=64)
    brand: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=300)
    piece_count: int = Field(gt=0)
    artist: str | None = Field(default=None, max_length=200)
    dimensions: str | None = Field(default=None, max_length=100)
    image_url: str | None = Field(default=None, max_length=1000)


class PuzzleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    barcode: str | None
    brand: str
    title: str
    piece_count: int
    artist: str | None
    dimensions: str | None
    image_url: str | None
    source: str
    verified: bool


class LookupOut(BaseModel):
    """Scan result (plan §6): a match, or not_found with a fast manual path.

    not_found is a normal outcome (barcode coverage is poor, plan §13) and
    never blocks adding a puzzle; the client pre-fills the manual form with
    the scanned barcode either way.
    """

    status: Literal["found", "not_found"]
    puzzle: PuzzleOut | None = None
    source: Literal["catalog", "community", "provider"] | None = None
    confidence: float = Field(ge=0.0, le=1.0)
