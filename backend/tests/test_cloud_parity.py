"""Cloud config parity (plan §11/§12 Phase 5).

The acceptance criterion "cloud compose file boots the same image" is proven
twice here: statically (the compose file's env is exactly what the app's
Settings understand, open registration, one image for both roles) and
dynamically (the same binary boots under that env: health OK and open
registration works). Zero code divergence is the constraint under test.
"""

import os
import uuid
from pathlib import Path

import yaml
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings

COMPOSE_CLOUD = Path(__file__).resolve().parents[2] / "compose.cloud.yaml"


def _compose() -> dict:
    return yaml.safe_load(COMPOSE_CLOUD.read_text())


def _env_of(service: str) -> dict[str, str]:
    return _compose()["services"][service]["environment"]


def test_cloud_compose_exists_and_parses():
    services = _compose()["services"]
    assert {"api", "worker"} <= set(services)


def test_cloud_compose_one_image_two_roles():
    services = _compose()["services"]
    assert services["api"]["image"] == services["worker"]["image"]
    assert services["worker"]["command"] == ["worker"]


def test_cloud_compose_uses_open_registration():
    assert _env_of("api")["REGISTRATION_MODE"] == "open"


def test_cloud_compose_requires_jwt_secret():
    # No default: a parity boot passes one inline; production sets it in env.
    assert _env_of("api")["JWT_SECRET"].startswith("${JWT_SECRET:?")


def test_cloud_compose_defaults_to_s3_compatible_storage():
    env = _env_of("api")
    assert env["STORAGE_BACKEND"].startswith("${STORAGE_BACKEND:-minio}")
    assert env["STORAGE_S3_ENDPOINT"].startswith("${STORAGE_S3_ENDPOINT:-http://parity-s3:8333")


def test_cloud_compose_env_names_all_map_to_settings():
    """Every env var the compose file sets must be understood by the app
    (12-factor parity: config divergence is what §11 forbids)."""
    settings_fields = {field.upper() for field in get_settings().model_fields}
    unknown = {name for name in _env_of("api") if name not in settings_fields}
    assert not unknown, f"compose sets env vars the app does not know: {unknown}"


async def test_app_boots_under_cloud_compose_env(migrated_db, monkeypatch):
    """The §11 acceptance as a test: same binary, cloud config, boots and
    registers openly (the parity profile's configuration)."""
    from app.core.app import create_app

    for key, value in {
        "REGISTRATION_MODE": "open",
        "STORAGE_BACKEND": "minio",
        "STORAGE_S3_ENDPOINT": "http://parity-s3:8333",
        "STORAGE_S3_BUCKET": "piecekeeper-media",
        "STORAGE_S3_ACCESS_KEY": "parity",
        "STORAGE_S3_SECRET_KEY": "parity",
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    try:
        cloud_app = create_app()
        transport = ASGITransport(app=cloud_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            health = await client.get("/health")
            assert health.status_code == 200
            assert health.json() == {"status": "ok"}

            email = f"cloudparity-{uuid.uuid4().hex[:8]}@example.com"
            response = await client.post(
                "/api/v1/auth/register", json={"email": email, "password": "password123"}
            )
            assert response.status_code == 201, response.text
            # Not the first account on this DB (the auth suite ran first), so
            # the fresh-database bootstrap does not apply.
            assert response.json()["is_superuser"] is False
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
        assert os.environ.get("REGISTRATION_MODE", "invite") == "invite"
