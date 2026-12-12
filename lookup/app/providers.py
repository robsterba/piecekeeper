"""Upstream barcode providers. None of them are required.

The corpus is the primary source; upstreams fill the gaps. A provider
returns None for "unknown barcode" and raises only for conditions a retry
could fix (network, 5xx) — the same contract PieceKeeper's adapters use.
"""

from dataclasses import dataclass

import httpx

from app.normalize import clean_title, extract_piece_count


@dataclass(frozen=True)
class UpstreamMatch:
    brand: str
    title: str
    piece_count: int  # 0 when nobody said
    image_url: str | None
    source: str


class Upcitemdb:
    """/prod/tr trial endpoint (EXPLORER tier: no signup, ~100 lookups/day).

    The free tier is keyless — rate limits apply per IP. A paid DEV/PRO key
    (optional) upgrades the quota; it is sent as the user_key header.
    """

    name = "upcitemdb"
    base_url = "https://api.upcitemdb.com/prod/tr"

    async def lookup(self, barcode: str, client: httpx.AsyncClient) -> UpstreamMatch | None:
        from app.config import get_settings

        headers = {"accept": "application/json"}
        key = get_settings().upcitemdb_key
        if key:
            headers["user_key"] = key
        response = await client.get(f"{self.base_url}/{barcode}", headers=headers)
        if response.status_code == 404:
            return None
        if response.status_code == 429:
            raise RuntimeError("upcitemdb rate limit")  # retry later
        response.raise_for_status()
        body = response.json()
        if body.get("code") != "OK":
            return None
        items = body.get("items") or []
        if not items:
            return None
        item = items[0]
        title = clean_title(str(item.get("title") or ""))
        brand = clean_title(str(item.get("brand") or ""))
        if not title:
            return None
        piece_count = extract_piece_count(title, str(item.get("category") or "")) or 0
        images = item.get("images") or []
        image_url = str(images[0]) if images else None
        return UpstreamMatch(
            brand=brand,
            title=title,
            piece_count=piece_count,
            image_url=image_url,
            source=self.name,
        )


def configured_upstreams() -> list[Upcitemdb]:
    """The upstream chain, in priority order. Currently one optional member."""
    return [Upcitemdb()]
