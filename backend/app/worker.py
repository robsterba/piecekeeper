"""Background worker application (procrastinate, Postgres-backed task queue).

Same image as the API, different entrypoint ("one image, two roles"). Phase 0
wires the transport and schema; real tasks (image processing, barcode
lookups) register on this app from Phase 2 onward.
"""

from procrastinate import App, PsycopgConnector

from app.core.config import get_settings

connector = PsycopgConnector(conninfo=get_settings().postgres_dsn)
procrastinate_app = App(connector=connector)
