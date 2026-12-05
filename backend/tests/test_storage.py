"""Storage abstraction (build plan §8): local volume backend contract, the
config-driven factory, key jailing, and the signed media URL mechanism that
lets <img> tags fetch workspace-private photos without bearer tokens.
"""

import time

import pytest

from app.core.media_tokens import sign_photo_url, verify_photo_signature
from app.core.storage import (
    LocalStorage,
    StorageError,
    StorageNotFound,
    get_storage,
)


@pytest.fixture
def storage(tmp_path):
    return LocalStorage(str(tmp_path / "media"))


async def test_local_roundtrip(storage):
    await storage.put("photos/abc", b"bytes", "image/jpeg")
    assert await storage.get("photos/abc") == b"bytes"
    await storage.delete("photos/abc")
    with pytest.raises(StorageNotFound):
        await storage.get("photos/abc")


async def test_local_put_creates_directories(storage):
    await storage.put("photos/2025/xyz", b"data", "image/jpeg")
    assert await storage.get("photos/2025/xyz") == b"data"


async def test_local_missing_key_raises_not_found(storage):
    with pytest.raises(StorageNotFound):
        await storage.get("photos/never-added")


async def test_local_delete_missing_key_is_fine(storage):
    await storage.delete("photos/gone")  # no raise


async def test_local_jails_keys_outside_root(storage, tmp_path):
    (tmp_path / "outside.txt").write_bytes(b"secret")
    with pytest.raises(StorageError):
        await storage.get("../outside.txt")
    with pytest.raises(StorageError):
        await storage.put("../escape", b"x", "image/jpeg")
    # Absolute paths resolve inside the jail, never at the OS root.
    with pytest.raises(StorageError):
        await storage.get("/etc/passwd")


async def test_local_directory_key_rejected(storage):
    await storage.put("photos/nested/x", b"d", "image/jpeg")
    with pytest.raises(StorageError):
        await storage.get("photos/nested")


async def test_factory_returns_local_backend(monkeypatch, tmp_path):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "storage_local_dir", str(tmp_path), raising=False)
    backend = get_storage()
    assert isinstance(backend, LocalStorage)


async def test_factory_s3_minio_placeholder(monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "storage_backend", "s3", raising=False)
    with pytest.raises(NotImplementedError, match="Phase 5"):
        await get_storage().put("k", b"x", "image/jpeg")
    monkeypatch.setattr(settings, "storage_backend", "minio", raising=False)
    with pytest.raises(NotImplementedError, match="Phase 5"):
        await get_storage().get("k")


# ---- Signed media URLs (plan §8: "signed URLs when S3") ---------------------


def test_sign_and_verify_roundtrip():
    url = sign_photo_url("ph-id", variant="web", base_path="/api/v1/media/photos/ph-id")
    assert url.startswith("/api/v1/media/photos/ph-id?variant=web&exp=")
    query = dict(pair.split("=", 1) for pair in url.split("?")[1].split("&"))
    assert verify_photo_signature("ph-id", int(query["exp"]), query["sig"])


def test_signature_is_photo_and_time_bound():
    url = sign_photo_url("ph-id", variant="original", base_path="/base")
    query = dict(pair.split("=", 1) for pair in url.split("?")[1].split("&"))
    exp, sig = int(query["exp"]), query["sig"]
    assert not verify_photo_signature("other-photo", exp, sig)  # bound to the photo
    assert not verify_photo_signature("ph-id", exp, "forged")  # constant-time compare


def test_expired_signature_rejected():
    url = sign_photo_url("ph-id", variant="original", base_path="/base", ttl_seconds=-600)
    query = dict(pair.split("=", 1) for pair in url.split("?")[1].split("&"))
    assert int(query["exp"]) < int(time.time())
    assert not verify_photo_signature("ph-id", int(query["exp"]), query["sig"])
