"""Stats: pure math (buckets, pieces/min) and the summary aggregation API."""

import uuid

import pytest

from app.modules.completions.service import pieces_per_minute
from app.modules.stats.service import bucket_label
from tests.conftest import add_item, bearer, invited_user, log_completion

PASSWORD = "puzzlelover123"


@pytest.mark.parametrize(
    ("piece_count", "expected"),
    [
        (0, "<500"),
        (1, "<500"),
        (499, "<500"),
        (500, "500-999"),
        (999, "500-999"),
        (1000, "1000-1499"),
        (1499, "1000-1499"),
        (1500, "1500-1999"),
        (1999, "1500-1999"),
        (2000, "2000-2999"),
        (2999, "2000-2999"),
        (3000, "3000+"),
        (18000, "3000+"),
    ],
)
def test_bucket_label(piece_count, expected):
    assert bucket_label(piece_count) == expected


@pytest.mark.parametrize(
    ("seconds", "pieces", "expected"),
    [
        (6000, 1000, 10.0),
        (3600, 500, 8.33),  # rounded to 2 decimals
        (90, 1500, 1000.0),
        (0, 1000, 0.0),  # untimed entry
        (6000, 0, 0.0),  # impossible but safe
    ],
)
def test_pieces_per_minute(seconds, pieces, expected):
    assert pieces_per_minute(seconds, pieces) == expected


@pytest.fixture(scope="session")
async def statuser(api, admin):
    return await invited_user(api, admin, "statuser", PASSWORD)


async def test_summary_aggregates_across_buckets(api, statuser):
    marker = uuid.uuid4().hex[:6]
    small = await add_item(
        api,
        statuser["tokens"],
        puzzle={"brand": f"B{marker}a", "title": f"T{marker}a", "piece_count": 500},
    )
    medium = await add_item(
        api,
        statuser["tokens"],
        puzzle={"brand": f"B{marker}b", "title": f"T{marker}b", "piece_count": 1000},
    )
    large = await add_item(
        api,
        statuser["tokens"],
        puzzle={"brand": f"B{marker}c", "title": f"T{marker}c", "piece_count": 3000},
    )
    await log_completion(api, statuser["tokens"], small["id"], active_seconds=3000)   # 10 ppm
    await log_completion(api, statuser["tokens"], medium["id"], active_seconds=6000)  # 10 ppm
    await log_completion(api, statuser["tokens"], large["id"], active_seconds=30000)  # 6 ppm

    response = await api.get("/api/v1/stats/summary", headers=bearer(statuser["tokens"]))
    assert response.status_code == 200
    summary = response.json()
    assert summary["completions"] == 3
    assert summary["total_active_seconds"] == 39000
    assert summary["total_pieces"] == 4500
    assert summary["pieces_per_minute"] == 6.92  # 4500 / 650 min

    buckets = {b["label"]: b for b in summary["by_bucket"]}
    assert buckets["500-999"]["completions"] == 1
    assert buckets["500-999"]["pieces_per_minute"] == 10.0
    assert buckets["1000-1499"]["completions"] == 1
    assert buckets["1000-1499"]["pieces_per_minute"] == 10.0
    assert buckets["3000+"]["completions"] == 1
    assert buckets["3000+"]["pieces_per_minute"] == 6.0
    # All six buckets are always present (stable shape for dashboards).
    assert [b["label"] for b in summary["by_bucket"]] == [
        "<500",
        "500-999",
        "1000-1499",
        "1500-1999",
        "2000-2999",
        "3000+",
    ]
    assert buckets["<500"]["completions"] == 0


async def test_summary_empty_for_new_user(api, admin):
    fresh = await invited_user(api, admin, "fresh", PASSWORD)
    response = await api.get("/api/v1/stats/summary", headers=bearer(fresh["tokens"]))
    assert response.status_code == 200
    summary = response.json()
    assert summary["completions"] == 0
    assert summary["pieces_per_minute"] == 0.0
    assert len(summary["by_bucket"]) == 6


async def test_summary_does_not_leak_across_users(api, admin, statuser):
    """Only the requesting user's workspaces are aggregated."""
    other = await invited_user(api, admin, "statother", PASSWORD)
    response = await api.get("/api/v1/stats/summary", headers=bearer(other["tokens"]))
    assert response.status_code == 200
    assert response.json()["completions"] == 0
