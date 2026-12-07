"""Stats: pure math (buckets, pieces/min) and the summary aggregation API."""

import io
import uuid
from datetime import date

import pytest
from PIL import Image

from app.modules.completions.service import pieces_per_minute
from app.modules.stats.service import (
    SpeedRow,
    bucket_label,
    parse_speed_modes,
    speed_points,
    speed_records,
)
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
    await log_completion(api, statuser["tokens"], small["id"], active_seconds=3000)  # 10 ppm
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


async def test_summary_counts_untimed_without_skewing_rate(api, admin):
    """Untimed completions count as completed and add their pieces, but the
    pieces/min rate is computed over timed solving only."""
    statuser = await invited_user(api, admin, "untimedstat", PASSWORD)
    marker = uuid.uuid4().hex[:6]
    timed = await add_item(
        api,
        statuser["tokens"],
        puzzle={"brand": f"B{marker}t", "title": f"T{marker}t", "piece_count": 1000},
    )
    untimed = await add_item(
        api,
        statuser["tokens"],
        puzzle={"brand": f"B{marker}u", "title": f"T{marker}u", "piece_count": 2000},
    )
    await log_completion(api, statuser["tokens"], timed["id"], active_seconds=6000)  # 10 ppm
    await log_completion(api, statuser["tokens"], untimed["id"], active_seconds=0)

    response = await api.get("/api/v1/stats/summary", headers=bearer(statuser["tokens"]))
    assert response.status_code == 200
    summary = response.json()
    assert summary["completions"] == 2
    assert summary["total_active_seconds"] == 6000
    assert summary["total_pieces"] == 3000
    # 1000 timed pieces / 100 min — not deflated by the untimed 2000.
    assert summary["pieces_per_minute"] == 10.0

    buckets = {b["label"]: b for b in summary["by_bucket"]}
    assert buckets["1000-1499"]["pieces_per_minute"] == 10.0
    assert buckets["2000-2999"]["completions"] == 1
    assert buckets["2000-2999"]["pieces_per_minute"] == 0.0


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


# ---- Speed puzzling (build plan §7) -------------------------------------------


def test_speed_records_picks_best_per_bucket():
    rows = [
        SpeedRow(uuid.uuid4(), "Slow", 500, 600, date(2026, 1, 1), 1, None, "speed"),
        SpeedRow(uuid.uuid4(), "Fast", 500, 300, date(2026, 2, 1), 2, None, "speed"),
        SpeedRow(uuid.uuid4(), "Big", 2500, 6000, date(2026, 3, 1), 1, None, "competition"),
    ]
    records = speed_records(rows)
    # BUCKETS order, only populated buckets.
    assert [r.label for r in records] == ["500-999", "2000-2999"]
    best = records[0]
    assert best.title == "Fast"
    assert best.pieces_per_minute == 100.0
    assert best.active_seconds == 300  # raw time travels with the record (§7)
    assert best.group_size == 2
    assert best.mode == "speed"
    assert records[1].mode == "competition"


def test_speed_points_one_per_completion():
    rows = [
        SpeedRow(uuid.uuid4(), "A", 500, 300, date(2026, 1, 1), 1, None, "speed"),
        SpeedRow(uuid.uuid4(), "B", 1000, 600, date(2026, 2, 1), 1, None, "competition"),
    ]
    points = speed_points(rows)
    assert [(p.piece_count, p.pieces_per_minute) for p in points] == [(500, 100.0), (1000, 100.0)]
    assert [p.mode for p in points] == ["speed", "competition"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("speed", ("speed",)),
        ("competition", ("competition",)),
        ("speed,competition", ("speed", "competition")),
        (" competition , speed , speed ", ("competition", "speed")),  # dedupe keeps order
    ],
)
def test_parse_speed_modes_accepts_subset(raw, expected):
    assert parse_speed_modes(raw) == expected


@pytest.mark.parametrize("bad", ["", "   ", "casual", "speed,casual", "blitz"])
def test_parse_speed_modes_rejects_invalid(bad):
    with pytest.raises(ValueError):
        parse_speed_modes(bad)


def _png_bytes() -> bytes:
    image = Image.new("RGB", (8, 8), (120, 40, 200))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


async def test_speed_stats_records_points_history(api, admin):
    """Records keep the best rate per bucket; history is newest-first with thumbs."""
    speeder = await invited_user(api, admin, "speeder", PASSWORD)
    marker = uuid.uuid4().hex[:6]

    def puzzle(n: str, pieces: int) -> dict:
        return {"brand": f"B{marker}{n}", "title": f"T{marker}{n}", "piece_count": pieces}

    slow = await add_item(api, speeder["tokens"], puzzle=puzzle("s", 500))
    fast = await add_item(api, speeder["tokens"], puzzle=puzzle("f", 500))
    big = await add_item(api, speeder["tokens"], puzzle=puzzle("b", 2500))
    casual = await add_item(api, speeder["tokens"], puzzle=puzzle("c", 1500))

    await log_completion(
        api,
        speeder["tokens"],
        slow["id"],
        active_seconds=600,
        mode="speed",
        finished_at="2026-01-01",
    )
    await log_completion(
        api,
        speeder["tokens"],
        fast["id"],
        active_seconds=300,
        mode="speed",
        finished_at="2026-02-01",
    )
    big_completion = await log_completion(
        api,
        speeder["tokens"],
        big["id"],
        active_seconds=6000,
        mode="speed",
        finished_at="2026-03-01",
    )
    await log_completion(api, speeder["tokens"], casual["id"], active_seconds=3600)  # casual

    # A photo on the newest speed completion: its signed thumb shows in history.
    upload = await api.post(
        f"/api/v1/completions/{big_completion['id']}/photos",
        headers=bearer(speeder["tokens"]),
        files={"file": ("photo.png", _png_bytes(), "image/png")},
    )
    assert upload.status_code == 201, upload.text

    response = await api.get("/api/v1/stats/speed", headers=bearer(speeder["tokens"]))
    assert response.status_code == 200
    stats = response.json()

    assert [r["label"] for r in stats["records"]] == ["500-999", "2000-2999"]
    assert stats["records"][0]["title"] == f"T{marker}f"
    assert stats["records"][0]["pieces_per_minute"] == 100.0
    assert stats["records"][0]["active_seconds"] == 300
    assert stats["records"][1]["pieces_per_minute"] == 25.0

    # Scatter points cover every speed completion (casual excluded).
    assert len(stats["points"]) == 3
    assert {(p["piece_count"], p["pieces_per_minute"]) for p in stats["points"]} == {
        (500, 50.0),
        (500, 100.0),
        (2500, 25.0),
    }

    # History is newest-first; only the photographed completion has a thumb.
    assert [h["title"] for h in stats["history"]] == [
        f"T{marker}b",
        f"T{marker}f",
        f"T{marker}s",
    ]
    assert stats["history"][0]["thumb_url"].startswith("/api/v1/media/photos/")
    assert stats["history"][1]["thumb_url"] is None
    assert stats["history"][0]["group_size"] == 1


async def test_speed_stats_modes_filter_competition_from_casual(api, admin):
    """Competition stats are viewable on their own or aggregated with speed
    runs; casual never appears, and untimed solves carry no rate to chart."""
    speeder = await invited_user(api, admin, "modespeed", PASSWORD)
    marker = uuid.uuid4().hex[:6]

    def puzzle(n: str, pieces: int) -> dict:
        return {"brand": f"B{marker}{n}", "title": f"T{marker}{n}", "piece_count": pieces}

    spd = await add_item(api, speeder["tokens"], puzzle=puzzle("s", 500))
    comp = await add_item(api, speeder["tokens"], puzzle=puzzle("k", 1000))
    casual = await add_item(api, speeder["tokens"], puzzle=puzzle("c", 1500))
    untimed = await add_item(api, speeder["tokens"], puzzle=puzzle("u", 500))

    await log_completion(api, speeder["tokens"], spd["id"], active_seconds=300, mode="speed")
    await log_completion(api, speeder["tokens"], comp["id"], active_seconds=600, mode="competition")
    await log_completion(api, speeder["tokens"], casual["id"], active_seconds=60)  # casual
    await log_completion(api, speeder["tokens"], untimed["id"], active_seconds=0, mode="speed")

    def fetch(modes: str | None = None):
        params = {"modes": modes} if modes else None
        return api.get("/api/v1/stats/speed", headers=bearer(speeder["tokens"]), params=params)

    # Default stays speed-only (backwards compatible); untimed excluded.
    default = (await fetch()).json()
    assert [p["piece_count"] for p in default["points"]] == [500]
    assert default["points"][0]["mode"] == "speed"

    # Competition on its own.
    competition = (await fetch("competition")).json()
    assert [(p["piece_count"], p["mode"]) for p in competition["points"]] == [(1000, "competition")]
    assert competition["records"][0]["label"] == "1000-1499"
    assert competition["records"][0]["mode"] == "competition"
    assert competition["history"][0]["mode"] == "competition"

    # Aggregate: both competitive modes, casual and untimed still excluded.
    both = (await fetch("speed,competition")).json()
    assert {(p["piece_count"], p["mode"]) for p in both["points"]} == {
        (500, "speed"),
        (1000, "competition"),
    }
    assert {r["label"] for r in both["records"]} == {"500-999", "1000-1499"}

    # Casual is not a speed-dashboard mode; anything bogus is a 422.
    for bad in ("casual", "blitz"):
        response = await fetch(bad)
        assert response.status_code == 422, bad


async def test_speed_stats_do_not_leak_across_users(api, admin):
    speeder = await invited_user(api, admin, "leakspeed", PASSWORD)
    item = await add_item(api, speeder["tokens"])
    await log_completion(api, speeder["tokens"], item["id"], active_seconds=300, mode="speed")

    other = await invited_user(api, admin, "leakother", PASSWORD)
    response = await api.get("/api/v1/stats/speed", headers=bearer(other["tokens"]))
    assert response.status_code == 200
    assert response.json() == {"records": [], "points": [], "history": []}
