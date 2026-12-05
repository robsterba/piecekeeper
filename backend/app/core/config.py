from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App configuration. 12-factor: everything comes from the environment.

    Docker compose and CI provide these via env vars; local dev via backend/.env
    or the repo-root .env used by compose.
    """

    database_url: str = "postgresql+asyncpg://piecekeeper:piecekeeper@localhost:5432/piecekeeper"
    jwt_secret: str = ""
    registration_mode: Literal["invite", "open"] = "invite"
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_seconds: int = 2_592_000  # 30 days
    cors_origins: list[str] = []

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def postgres_dsn(self) -> str:
        """Plain DSN (no SQLAlchemy driver suffix) for psycopg-based tools (procrastinate)."""
        url = self.database_url
        for driver in ("+asyncpg", "+psycopg", "+psycopg2"):
            url = url.replace(driver, "")
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
