"""Catalog worker tasks: provider barcode enrichment (plan §6)."""

from app.core.db import get_session_factory
from app.core.tasks import procrastinate_app
from app.modules.catalog import service
from app.modules.catalog.providers import configured_providers


@procrastinate_app.task(name=service.ENRICH_TASK, pass_context=False)
async def enrich_barcode(barcode: str) -> None:
    providers = configured_providers()
    async with get_session_factory()() as session:
        await service.enrich_barcode(session, barcode, providers)
