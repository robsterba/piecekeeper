"""Storage abstraction (build plan §8): local volume and S3-compatible
backend contracts, the config-driven factory, key jailing, and the signed
media URL mechanism that lets <img> tags fetch workspace-private photos
without bearer tokens.

S3Storage tests run against a real SeaweedFS container (same spirit as the
testcontainers Postgres: real backend, never a mock). MinIO deleted its Docker
Hub images in Sep 2026 (community edition archived), so the S3-compatible
parity backend here is SeaweedFS; any S3-compatible server works against
S3Storage.
"""

import time
import uuid

import boto3
import pytest
from botocore.exceptions import ClientError
from testcontainers.core.container import DockerContainer

from app.core.media_tokens import sign_photo_url, verify_photo_signature
from app.core.storage import (
    LocalStorage,
    S3Storage,
    StorageError,
    StorageNotFound,
    get_storage,
)

S3_TEST_BUCKET = "piecekeeper-test"
S3_IMAGE = "chrislusf/seaweedfs:latest"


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


async def test_factory_returns_s3_backend_for_s3_and_minio(monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "storage_backend", "s3", raising=False)
    monkeypatch.setattr(settings, "storage_s3_bucket", "media", raising=False)
    monkeypatch.setattr(settings, "storage_s3_endpoint", "", raising=False)
    assert isinstance(get_storage(), S3Storage)

    monkeypatch.setattr(settings, "storage_backend", "minio", raising=False)
    monkeypatch.setattr(settings, "storage_s3_endpoint", "", raising=False)
    with pytest.raises(StorageError, match="STORAGE_S3_ENDPOINT"):
        get_storage()
    monkeypatch.setattr(settings, "storage_s3_endpoint", "http://minio:9000", raising=False)
    assert isinstance(get_storage(), S3Storage)


def test_s3_storage_requires_bucket():
    with pytest.raises(StorageError, match="STORAGE_S3_BUCKET"):
        S3Storage("")


# ---- S3-compatible backend (real SeaweedFS; plan §8/§11) ----------------------


@pytest.fixture(scope="module")
def s3_endpoint():
    """A real S3-compatible server: SeaweedFS all-in-one (S3 API on :8333).

    Anonymous by default, so any non-empty credentials are accepted.
    """
    container = (
        DockerContainer(S3_IMAGE).with_command("server -dir=/data -s3").with_exposed_ports(8333)
    )
    container.start()
    try:
        endpoint = f"http://{container.get_container_host_ip()}:{container.get_exposed_port(8333)}"
        client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id="none",
            aws_secret_access_key="none",
            region_name="us-east-1",
        )
        deadline = time.monotonic() + 60
        last_error: Exception | None = None
        while time.monotonic() < deadline:
            try:
                client.list_buckets()
                yield endpoint
                return
            except Exception as exc:  # not up yet
                last_error = exc
                time.sleep(1)
        raise RuntimeError(f"SeaweedFS S3 endpoint never became ready: {last_error}")
    finally:
        container.stop()


@pytest.fixture(scope="module")
def raw_s3(s3_endpoint):
    client = boto3.client(
        "s3",
        endpoint_url=s3_endpoint,
        aws_access_key_id="none",
        aws_secret_access_key="none",
        region_name="us-east-1",
    )
    try:
        client.create_bucket(Bucket=S3_TEST_BUCKET)
    except ClientError:
        pass  # module-scoped: bucket already created by an earlier test run
    return client


@pytest.fixture(scope="module")
def s3_storage(s3_endpoint, raw_s3):
    return S3Storage(
        S3_TEST_BUCKET,
        endpoint=s3_endpoint,
        access_key="none",
        secret_key="none",
    )


async def test_s3_roundtrip(s3_storage):
    key = f"photos/{uuid.uuid4().hex}.jpg"
    await s3_storage.put(key, b"bytes", "image/jpeg")
    assert await s3_storage.get(key) == b"bytes"
    await s3_storage.delete(key)
    with pytest.raises(StorageNotFound):
        await s3_storage.get(key)


async def test_s3_stores_content_type(s3_storage, raw_s3):
    key = f"photos/{uuid.uuid4().hex}.webp"
    await s3_storage.put(key, b"data", "image/webp")
    head = raw_s3.head_object(Bucket=S3_TEST_BUCKET, Key=key)
    assert head["ContentType"] == "image/webp"


async def test_s3_missing_key_raises_not_found(s3_storage):
    with pytest.raises(StorageNotFound):
        await s3_storage.get("photos/never-added")


async def test_s3_delete_missing_key_is_fine(s3_storage):
    await s3_storage.delete("photos/gone")  # no raise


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
