"""Procrastinate task queue plumbing (build plan §3: in-process event bus
enrichment for slow work — barcode provider lookups, photo derivatives).

The App lives here so both entrypoints share it:
- the API (any process) defers jobs with ``defer()``
- the worker registers and executes tasks (see ``register_tasks``)

API-side deferral is best-effort: if the queue write fails the request still
succeeds (a photo without derivatives still serves its original; a barcode
miss still returns not_found).
"""

import logging
from typing import Any

from procrastinate import App, PsycopgConnector

from app.core.config import get_settings

logger = logging.getLogger(__name__)

connector = PsycopgConnector(conninfo=get_settings().postgres_dsn)
procrastinate_app = App(connector=connector)

# The worker CLI opens the connector itself; in the API process it is opened
# lazily on first defer (ASGI apps have no lifespan here).
_connector_open = False


async def _ensure_open() -> None:
    global _connector_open
    if not _connector_open:
        await procrastinate_app.connector.open_async()
        _connector_open = True


async def defer(name: str, **kwargs: Any) -> None:
    """Enqueue a task by name. Never raises; queue problems are logged only."""
    try:
        payload = {key: value for key, value in kwargs.items() if value is not None}
        await _ensure_open()
        await procrastinate_app.configure_task(name, allow_unknown=True).defer_async(**payload)
    except Exception:
        logger.exception("Failed to defer task %s", name)


def register_tasks() -> None:
    """Import task modules so their @procrastinate_app.task decorators register.

    Called by the worker entrypoint only; the API defers by name and never
    needs the registry.
    """
    import app.modules.catalog.tasks  # noqa: F401  (registration side effect)
    import app.modules.completions.tasks  # noqa: F401  (registration side effect)
    import app.modules.recommendations.tasks  # noqa: F401  (registration side effect)
