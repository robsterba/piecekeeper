"""Schemas for the add-by-URL lookup (build brief: add-by-url)."""

from typing import Literal

from pydantic import BaseModel, Field

from app.modules.catalog.schemas import PuzzleOut


class UrlLookupIn(BaseModel):
    """A store product URL the user pasted. Shape validation (scheme, host,
    SSRF guard) happens in the service, which owns the error vocabulary."""

    url: str = Field(min_length=1, max_length=2000)


class UrlLookupOut(BaseModel):
    """Extracted puzzle details from a store page, as an unverified hint.

    Every extraction field is nullable: a page that yields only a title and
    an image is still a useful prefill. ``not_found`` (with a reason when we
    know one) is a normal outcome — Amazon-style bot-walls are expected —
    and never blocks manual entry. When the page publishes a GTIN, it runs
    through the same barcode pipeline a scan uses, and ``catalog_match``
    carries the resolved entry; the top-level fields are the merged prefill
    (catalog data wins, store data fills gaps).
    """

    url: str
    domain: str
    status: Literal["found", "not_found"]
    reason: Literal["timeout", "blocked", "not_html"] | None = None
    title: str | None = None
    brand: str | None = None
    piece_count: int | None = Field(default=None, ge=1)
    artist: str | None = None
    dimensions: str | None = None
    image_url: str | None = None
    barcode: str | None = None
    catalog_match: PuzzleOut | None = None
