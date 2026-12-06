"""Catalog management (v0.2.0): trusted editing of catalog entries.

Phase 4 made verified entries immutable for everyone; management adds a
trusted editor — the superuser — who can fix any entry (verified included,
verification preserved). Edits land on the shared catalog, so every
collection item referencing the puzzle picks up the corrected data, and
historical rates re-compute from the live piece count.
"""

import uuid

from .conftest import add_item, bearer, invited_user, log_completion

PASSWORD = "correct-horse-battery"


def _suffix() -> str:
    return uuid.uuid4().hex[:8]


async def _entry(api, owner: dict, **puzzle_fields) -> dict:
    """Owner contributes a catalog entry; returns the catalog puzzle."""
    puzzle = {
        "brand": "Pomegranate Artesa",
        "title": f"Sierra Spring {_suffix()}",
        "piece_count": 1000,
        "barcode": f"7{_suffix()}",
    }
    puzzle.update(puzzle_fields)
    item = await add_item(api, owner["tokens"], puzzle=puzzle)
    return item["puzzle"]


async def test_superuser_edits_verified_entry_and_keeps_verified(api, admin):
    owner = await invited_user(api, admin, "mgmt1", PASSWORD)
    puzzle = await _entry(api, owner)

    confirm = await api.post(
        f"/api/v1/catalog/puzzles/{puzzle['id']}/confirm", headers=bearer(admin["tokens"])
    )
    assert confirm.status_code == 200

    response = await api.patch(
        f"/api/v1/catalog/puzzles/{puzzle['id']}",
        headers=bearer(admin["tokens"]),
        json={"piece_count": 500, "brand": "Pomegranate", "artist": "Kim Wiggins"},
    )
    assert response.status_code == 200, response.text
    corrected = response.json()
    assert corrected["piece_count"] == 500
    assert corrected["brand"] == "Pomegranate"
    assert corrected["artist"] == "Kim Wiggins"
    # A trusted fix, not a re-verification: the entry stays verified and
    # the original scan confirmation's provenance is untouched.
    assert corrected["verified"] is True
    assert corrected["verified_by_user_id"] == admin["user"]["id"]


async def test_verified_entry_edit_propagates_to_collection_items(api, admin):
    owner = await invited_user(api, admin, "mgmt2", PASSWORD)
    puzzle = await _entry(api, owner, piece_count=1000)
    items = await api.get(
        "/api/v1/collection/items",
        headers=bearer(owner["tokens"]),
        params={"q": puzzle["title"]},
    )
    item_id = items.json()["items"][0]["id"]

    await api.post(
        f"/api/v1/catalog/puzzles/{puzzle['id']}/confirm", headers=bearer(admin["tokens"])
    )
    edit = await api.patch(
        f"/api/v1/catalog/puzzles/{puzzle['id']}",
        headers=bearer(admin["tokens"]),
        json={"piece_count": 500},
    )
    assert edit.status_code == 200

    # The catalog is shared: the owner's item immediately shows the fix.
    detail = await api.get(f"/api/v1/collection/items/{item_id}", headers=bearer(owner["tokens"]))
    assert detail.json()["puzzle"]["piece_count"] == 500


async def test_piece_count_edit_re_rates_historical_completions(api, admin):
    owner = await invited_user(api, admin, "mgmt3", PASSWORD)
    puzzle = await _entry(api, owner, piece_count=1000)
    items = await api.get(
        "/api/v1/collection/items",
        headers=bearer(owner["tokens"]),
        params={"q": puzzle["title"]},
    )
    item_id = items.json()["items"][0]["id"]
    await log_completion(api, owner["tokens"], item_id, active_seconds=6000)

    # 1000 pieces / 100 min = 10.0 pieces/min before the fix.
    before = await api.get(
        "/api/v1/completions", headers=bearer(owner["tokens"]), params={"item_id": item_id}
    )
    assert before.json()[0]["pieces_per_minute"] == 10.0

    await api.post(
        f"/api/v1/catalog/puzzles/{puzzle['id']}/confirm", headers=bearer(admin["tokens"])
    )
    edit = await api.patch(
        f"/api/v1/catalog/puzzles/{puzzle['id']}",
        headers=bearer(admin["tokens"]),
        json={"piece_count": 500},
    )
    assert edit.status_code == 200

    # Rates are computed from the live piece count: the box said 500, so the
    # history honestly re-rates to 5.0 — a typo fix, not a rewrite.
    after = await api.get(
        "/api/v1/completions", headers=bearer(owner["tokens"]), params={"item_id": item_id}
    )
    assert after.json()[0]["pieces_per_minute"] == 5.0


async def test_superuser_edit_of_strangers_unverified_entry_verifies(api, admin):
    # The confirm-on-correct rule is role-independent: a superuser who is
    # not the contributor verifies the entry by correcting it, like anyone
    # else with the box in hand.
    owner = await invited_user(api, admin, "mgmt4", PASSWORD)
    puzzle = await _entry(api, owner, piece_count=999)

    response = await api.patch(
        f"/api/v1/catalog/puzzles/{puzzle['id']}",
        headers=bearer(admin["tokens"]),
        json={"piece_count": 1000},
    )
    assert response.status_code == 200, response.text
    corrected = response.json()
    assert corrected["piece_count"] == 1000
    assert corrected["verified"] is True
    assert corrected["verified_by_user_id"] == admin["user"]["id"]


async def test_browse_lists_recent_entries_first(api, admin):
    owner = await invited_user(api, admin, "mgmt5", PASSWORD)
    first = await _entry(api, owner)
    second = await _entry(api, owner)
    third = await _entry(api, owner)

    browse = await api.get("/api/v1/catalog/puzzles", headers=bearer(owner["tokens"]))
    assert browse.status_code == 200
    ids = [p["id"] for p in browse.json()]
    assert ids[:3] == [third["id"], second["id"], first["id"]]

    capped = await api.get(
        "/api/v1/catalog/puzzles", headers=bearer(owner["tokens"]), params={"limit": 2}
    )
    assert [p["id"] for p in capped.json()][:2] == [third["id"], second["id"]]

    # A search still filters and stays title-ordered.
    search = await api.get(
        "/api/v1/catalog/puzzles",
        headers=bearer(owner["tokens"]),
        params={"q": first["title"]},
    )
    assert search.status_code == 200
    assert first["id"] in [p["id"] for p in search.json()]
