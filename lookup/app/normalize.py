"""Title cleanup and piece-count extraction.

The corpus stores raw retail titles ("Puzzle 1000 pcs. Landscape"), and
PieceKeeper wants a piece count. Titles announce pieces in a handful of
languages; a bare number is only trusted when the row already looks like a
puzzle (a "500 g" yogurt would otherwise become a 500-piece puzzle).
"""

import re

# Piece-count keywords across the corpus's main languages: EN pcs/pieces,
# DE Teile, FR pièces, ES piezas, CS dílů/díly.
_NUM = r"(\d{1,3}(?:[.,]\d{3})+|\d{1,5})"
_UNIT_RE = re.compile(
    _NUM + r"\s*[-–]?\s*(?:pcs\.?|pieces?|pc\b|teile?|pi[eè]ces?|d[ií]l[uůy]?|piezas?)\b",
    re.IGNORECASE,
)
_BARE_RE = re.compile(_NUM + r"\b")
_PUZZLE_RE = re.compile(r"puzzle|пазл|jigsaw", re.IGNORECASE)

MIN_PIECES = 50
MAX_PIECES = 32000


def normalize_barcode(barcode: str) -> str:
    """Mirror PieceKeeper's normalization (catalog service): plain strip."""
    return barcode.strip()


def clean_title(title: str) -> str:
    """Collapse whitespace; retail titles arrive with stray spacing."""
    return " ".join(title.split()).strip()


def looks_puzzle_like(*texts: str) -> bool:
    return any(_PUZZLE_RE.search(text or "") for text in texts)


def _parse_number(raw: str) -> int:
    return int(raw.replace(",", "").replace(".", ""))


def _plausible(count: int) -> bool:
    return MIN_PIECES <= count <= MAX_PIECES


def extract_piece_count(title: str, category: str = "", *, is_puzzle: bool = False) -> int | None:
    """Best-effort piece count from a retail title.

    Strategy: an explicit unit keyword wins ("1000 pcs", "1500 Teile");
    otherwise a bare plausible number is accepted only when the row looks
    like a puzzle already (category says so, or the caller knows better).
    Returns None when nothing trustworthy shows up.
    """
    text = title or ""
    for match in _UNIT_RE.finditer(text):
        count = _parse_number(match.group(1))
        if _plausible(count):
            return count
    if is_puzzle or looks_puzzle_like(text, category):
        for match in _BARE_RE.finditer(text):
            count = _parse_number(match.group(1))
            if _plausible(count):
                return count
    return None
