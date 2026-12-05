"""Export: CSV and JSON downloads of the full collection."""

import csv
import io
import json
import uuid

import pytest

from tests.conftest import (
    _email,
    add_item,
    bearer,
    create_invite,
    invited_user,
    make_user,
    personal_workspace,
)

PASSWORD = "puzzlelover123"


@pytest.fixture(scope="session")
async def exporter(api, admin):
    return await invited_user(api, admin, "exporter", PASSWORD)


async def _seed_items(api, tokens) -> list[dict]:
    marker = uuid.uuid4().hex[:6]
    first = await add_item(
        api,
        tokens,
        puzzle={
            "brand": f"Brand {marker}a",
            "title": f"Title {marker}a",
            "piece_count": 500,
            "barcode": f"402{uuid.uuid4().hex[:10]}",
        },
        status="completed",
        storage_location="Shelf 1",
        tags=["flowers", "spring"],
        notes="Favorite",
    )
    second = await add_item(
        api,
        tokens,
        puzzle={"brand": f"Brand {marker}b", "title": f"Title {marker}b", "piece_count": 2000},
        status="lent_out",
        borrower="Sam",
        tags=["winter"],
    )
    return [first, second]


async def test_csv_export(api, exporter):
    items = await _seed_items(api, exporter["tokens"])
    response = await api.get(
        "/api/v1/collection/export",
        headers=bearer(exporter["tokens"]),
        params={"format": "csv"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]

    rows = list(csv.DictReader(io.StringIO(response.text)))
    by_id = {row["id"]: row for row in rows}
    assert set(by_id) >= {item["id"] for item in items}
    first = by_id[items[0]["id"]]
    assert first["status"] == "completed"
    assert first["brand"] == items[0]["puzzle"]["brand"]
    assert first["piece_count"] == "500"
    assert first["tags"] == "flowers; spring"
    assert first["completions_count"] == "0"
    lent = by_id[items[1]["id"]]
    assert lent["borrower"] == "Sam"
    assert lent["lent_out_at"]


async def test_json_export(api, exporter):
    items = await _seed_items(api, exporter["tokens"])
    response = await api.get(
        "/api/v1/collection/export",
        headers=bearer(exporter["tokens"]),
        params={"format": "json"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert "attachment" in response.headers["content-disposition"]
    payload = json.loads(response.text)
    assert set(i["id"] for i in payload["items"]) >= {item["id"] for item in items}
    lent = next(i for i in payload["items"] if i["id"] == items[1]["id"])
    assert lent["borrower"] == "Sam"
    assert isinstance(lent["tags"], list)


async def test_export_scoped_to_own_workspaces(api, admin, exporter):
    other = await invited_user(api, admin, "expother", PASSWORD)
    mine = await _seed_items(api, exporter["tokens"])
    theirs = await _seed_items(api, other["tokens"])

    response = await api.get("/api/v1/collection/export", headers=bearer(exporter["tokens"]))
    ids = {row["id"] for row in csv.DictReader(io.StringIO(response.text))}
    assert {item["id"] for item in mine} <= ids
    assert all(item["id"] not in ids for item in theirs)


async def test_export_empty_collection_has_header_only(api, admin):
    # Chained invite: fresh shares only the inviter's (itemless) workspace,
    # not admin's, so no other test's items can appear here.
    inviter = await invited_user(api, admin, "expinviter", PASSWORD)
    inviter_ws = await personal_workspace(api, inviter["tokens"])
    invite = await create_invite(api, inviter["tokens"], inviter_ws["id"])
    fresh = await make_user(api, _email("expempty"), PASSWORD, invite["token"])
    response = await api.get("/api/v1/collection/export", headers=bearer(fresh["tokens"]))
    assert response.status_code == 200
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert rows == []
    assert "piece_count" in response.text  # header row is present
