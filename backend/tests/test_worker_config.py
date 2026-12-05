"""Worker (procrastinate) and config sanity."""

from app.core.config import get_settings


def test_worker_app_constructs():
    from app.worker import procrastinate_app

    assert procrastinate_app is not None
    assert procrastinate_app.connector is not None


def test_postgres_dsn_strips_sqlalchemy_driver():
    dsn = get_settings().postgres_dsn
    assert dsn.startswith("postgresql://")
    assert "+asyncpg" not in dsn


def test_health_unreachable_database_reports_unhealthy():
    import os

    old_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = "postgresql+asyncpg://nobody@127.0.0.1:1/nodb"
    get_settings.cache_clear()
    try:
        import asyncio

        from httpx import ASGITransport, AsyncClient

        from app.core.app import create_app

        async def _probe() -> int:
            app = create_app()
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as c:
                response = await c.get("/health")
                return response.status_code

        assert asyncio.run(_probe()) == 503
    finally:
        if old_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = old_url
        get_settings.cache_clear()
