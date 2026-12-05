"""Barcode lookup pipeline (build plan §6): endpoint resolution, provider
enrichment with the barcode_lookups cache, and the pluggable provider interface
exercised through fake providers (no real external API exists yet, §14).
"""

import uuid

import pytest
from sqlalchemy import select

from app.modules.catalog import service
from app.modules.catalog.models import BarcodeLookup, Puzzle
from app.modules.catalog.providers import LookupProvider, ProviderMatch

from .conftest import bearer, invited_user

PASSWORD = "correct-horse-battery"


class FakeProvider(LookupProvider):
    """Test double: canned results per barcode, optionally flaky."""

    name = "fake"

    def __init__(
        self,
        results: dict[str, ProviderMatch | None] | None = None,
        fail_on: set[str] | None = None,
    ):
        self.results = results or {}
        self.fail_on = fail_on or set()
        self.calls: list[str] = []

    async def lookup(self, barcode: str) -> ProviderMatch | None:
        self.calls.append(barcode)
        if barcode in self.fail_on:
            raise RuntimeError("provider API down")
        return self.results.get(barcode)


@pytest.fixture
async def scanner(api, admin):
    return await invited_user(api, admin, "scan", PASSWORD)


def _lookup(client, tokens, barcode):
    return client.get(f"/api/v1/catalog/lookup?barcode={barcode}", headers=bearer(tokens))


async def _arrange_puzzle(app, **fields) -> None:
    from app.core.db import get_session_factory

    async with get_session_factory()() as session:
        session.add(Puzzle(source="user", **fields))
        await session.commit()


# ---- Endpoint: synchronous local resolution -------------------------------


async def test_lookup_miss_without_providers(api, scanner):
    response = await _lookup(api, scanner["tokens"], f"400{uuid.uuid4().hex[:10]}")
    assert response.status_code == 200
    body = response.json()
    assert body == {"status": "not_found", "puzzle": None, "source": None, "confidence": 0.0}


async def test_lookup_verified_catalog_entry(api, scanner, app):
    barcode = f"401{uuid.uuid4().hex[:10]}"
    await _arrange_puzzle(
        app, barcode=barcode, brand="B", title="T", piece_count=500, verified=True
    )
    body = (await _lookup(api, scanner["tokens"], f" {barcode} ")).json()  # normalized
    assert body["status"] == "found"
    assert body["source"] == "catalog"
    assert body["confidence"] == 1.0
    assert body["puzzle"]["barcode"] == barcode


async def test_lookup_unverified_community_entry(api, scanner, app):
    barcode = f"402{uuid.uuid4().hex[:10]}"
    await _arrange_puzzle(app, barcode=barcode, brand="B", title="T", piece_count=500)
    body = (await _lookup(api, scanner["tokens"], barcode)).json()
    assert body["status"] == "found"
    assert body["source"] == "community"
    assert body["confidence"] == 0.6


async def test_lookup_requires_auth(api, scanner):
    response = await api.get("/api/v1/catalog/lookup?barcode=400123")
    assert response.status_code == 401


# ---- Miss with providers configured: defer to the worker -------------------


async def test_lookup_miss_defers_enrichment(api, scanner, monkeypatch):
    barcode = f"403{uuid.uuid4().hex[:10]}"
    monkeypatch.setattr(
        "app.modules.catalog.providers.configured_providers", lambda: [FakeProvider()]
    )
    deferred: list[dict] = []

    async def fake_defer(name, **kwargs):
        deferred.append({"name": name, **kwargs})

    monkeypatch.setattr("app.core.tasks.defer", fake_defer)
    await _lookup(api, scanner["tokens"], barcode)
    assert deferred == [{"name": service.ENRICH_TASK, "barcode": barcode}]


async def test_lookup_miss_without_providers_never_defers(api, scanner, monkeypatch):
    deferred: list[dict] = []

    async def fake_defer(name, **kwargs):
        deferred.append(kwargs)

    monkeypatch.setattr("app.core.tasks.defer", fake_defer)
    await _lookup(api, scanner["tokens"], f"499{uuid.uuid4().hex[:10]}")
    assert deferred == []


# ---- Worker enrichment: providers, catalog growth, negative cache ----------


async def _enrich(app, barcode, providers):
    from app.core.db import get_session_factory

    async with get_session_factory()() as session:
        await service.enrich_barcode(session, barcode, providers)


async def test_enrich_creates_provider_sourced_catalog_entry(api, scanner, app):
    barcode = f"404{uuid.uuid4().hex[:10]}"
    provider = FakeProvider(
        {barcode: ProviderMatch(brand="Cobble Hill", title="Harbor", piece_count=750)}
    )
    await _enrich(app, barcode, [provider])

    body = (await _lookup(api, scanner["tokens"], barcode)).json()
    assert body["status"] == "found"
    assert body["source"] == "provider"
    assert body["puzzle"]["brand"] == "Cobble Hill"


async def test_enrich_is_cached_no_repeat_provider_calls(app):
    barcode = f"405{uuid.uuid4().hex[:10]}"
    provider = FakeProvider({barcode: ProviderMatch(brand="B", title="T", piece_count=100)})
    await _enrich(app, barcode, [provider])
    await _enrich(app, barcode, [provider])  # cache row short-circuits
    assert provider.calls == [barcode]

    from app.core.db import get_session_factory

    async with get_session_factory()() as session:
        row = await session.get(BarcodeLookup, barcode)
        assert row is not None and row.found is True
        puzzle = (
            await session.execute(select(Puzzle).where(Puzzle.barcode == barcode))
        ).scalar_one()
        assert puzzle.source == "provider"
        assert puzzle.verified is False


async def test_enrich_priority_order_and_flaky_providers(app):
    barcode = f"406{uuid.uuid4().hex[:10]}"
    flaky = FakeProvider(fail_on={barcode})  # configured first, but down
    backup = FakeProvider({barcode: ProviderMatch(brand="B2", title="T2", piece_count=100)})
    await _enrich(app, barcode, [flaky, backup])

    from app.core.db import get_session_factory

    async with get_session_factory()() as session:
        row = await session.get(BarcodeLookup, barcode)
        assert row.found is True and row.provider == backup.name


async def test_enrich_negative_cache_blocks_repeat_calls(app):
    barcode = f"407{uuid.uuid4().hex[:10]}"
    provider = FakeProvider()  # miss
    await _enrich(app, barcode, [provider])

    from app.core.db import get_session_factory

    async with get_session_factory()() as session:
        row = await session.get(BarcodeLookup, barcode)
        assert row.found is False

    await _enrich(app, barcode, [provider])
    assert provider.calls == [barcode]


async def test_unknown_provider_name_fails_fast(monkeypatch):
    from app.core.config import get_settings
    from app.modules.catalog.providers import configured_providers

    monkeypatch.setattr(get_settings(), "lookup_providers", ["nope"], raising=False)
    with pytest.raises(RuntimeError, match="nope"):
        configured_providers()


async def test_worker_registers_phase2_tasks():
    import app.worker  # noqa: F401  (register_tasks runs on import)
    from app.core.tasks import procrastinate_app

    assert service.ENRICH_TASK in procrastinate_app.tasks
    assert "completions.process_photo" in procrastinate_app.tasks


async def test_defer_enqueues_a_real_job(migrated_db):
    """The API-side defer writes a real queue row (connector opens lazily);
    the worker executes by name. This is the contract between the two."""
    from sqlalchemy import text

    from app.core.db import get_engine
    from app.core.tasks import defer

    barcode = f"408{uuid.uuid4().hex[:10]}"
    await defer(service.ENRICH_TASK, barcode=barcode)
    await defer("completions.process_photo", photo_id=None)  # None args dropped

    async with get_engine().connect() as conn:
        rows = (
            await conn.execute(
                text("SELECT args FROM procrastinate_jobs WHERE task_name = :name"),
                {"name": service.ENRICH_TASK},
            )
        ).all()
    assert any(row[0]["barcode"] == barcode for row in rows)
