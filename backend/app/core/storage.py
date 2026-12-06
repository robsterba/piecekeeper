"""Object storage abstraction (build plan §8).

The app talks to ``StorageBackend`` only; concrete backends are selected by
``STORAGE_BACKEND`` config (12-factor, same app code for self-host and cloud):
``local`` (API-served volume), ``minio`` (S3-compatible, self-host parity),
and ``s3`` (cloud) share the S3Storage implementation — the protocol is
identical, only the endpoint differs.

Media is private (per-workspace photos), so nothing here serves files by
itself: keys are opaque strings like ``photos/<uuid>.jpg`` and the API
authorizes each access (completions router) before calling ``get``.
"""

import asyncio
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

from app.core.config import get_settings


class StorageError(Exception):
    """Base class for storage failures."""


class StorageNotFound(StorageError):
    """The requested key does not exist in the backend."""


class StorageBackend(ABC):
    """Write-once object storage contract: put bytes, read bytes, delete."""

    @abstractmethod
    async def put(self, key: str, data: bytes, content_type: str) -> None:
        """Store ``data`` at ``key``. Overwrites are not expected (unique keys)."""

    @abstractmethod
    async def get(self, key: str) -> bytes:
        """Return the bytes stored at ``key``; raises StorageNotFound if absent."""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Delete ``key``; missing keys are not an error."""


class LocalStorage(StorageBackend):
    """Named-volume backend for self-host: files under a root directory."""

    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        # Keys are app-generated, but normalize and jail them to the root
        # anyway: a key like "../secrets" must never escape the media volume.
        candidate = (self.root / key).resolve()
        if self.root != candidate and self.root not in candidate.parents:
            raise StorageError(f"Invalid storage key: {key!r}")
        if candidate.is_dir():
            raise StorageError(f"Invalid storage key: {key!r}")
        return candidate

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    async def get(self, key: str) -> bytes:
        path = self._path(key)
        try:
            return path.read_bytes()
        except FileNotFoundError:
            raise StorageNotFound(key) from None

    async def delete(self, key: str) -> None:
        try:
            self._path(key).unlink(missing_ok=True)
        except IsADirectoryError as exc:
            raise StorageError(f"Invalid storage key: {key!r}") from exc


class S3Storage(StorageBackend):
    """S3-compatible backend: MinIO for self-host parity, real S3 in the cloud.

    boto3 is blocking, so every call runs in a worker thread — the async
    StorageBackend contract holds for all backends.
    """

    def __init__(
        self,
        bucket: str,
        *,
        endpoint: str = "",
        access_key: str = "",
        secret_key: str = "",
        region: str = "us-east-1",
    ) -> None:
        if not bucket:
            raise StorageError("S3 storage requires STORAGE_S3_BUCKET to be set")
        self.bucket = bucket
        kwargs: dict[str, Any] = {"region_name": region}
        if endpoint:
            kwargs["endpoint_url"] = endpoint
        if access_key and secret_key:
            kwargs["aws_access_key_id"] = access_key
            kwargs["aws_secret_access_key"] = secret_key
        # Client construction does no network I/O; calls do.
        self._client = boto3.client("s3", **kwargs)

    def _put(self, key: str, data: bytes, content_type: str) -> None:
        try:
            self._client.put_object(
                Bucket=self.bucket, Key=key, Body=data, ContentType=content_type
            )
        except ClientError as exc:
            raise StorageError(f"S3 put failed for {key!r}: {exc}") from exc

    def _get(self, key: str) -> bytes:
        try:
            return self._client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
                raise StorageNotFound(key) from exc
            raise StorageError(f"S3 get failed for {key!r}: {exc}") from exc

    def _delete(self, key: str) -> None:
        try:
            self._client.delete_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            raise StorageError(f"S3 delete failed for {key!r}: {exc}") from exc

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        await asyncio.to_thread(self._put, key, data, content_type)

    async def get(self, key: str) -> bytes:
        return await asyncio.to_thread(self._get, key)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._delete, key)


def get_storage() -> StorageBackend:
    """Factory: the backend selected by settings, created per call (cheap)."""
    settings = get_settings()
    if settings.storage_backend == "local":
        return LocalStorage(settings.storage_local_dir)
    if settings.storage_backend == "minio" and not settings.storage_s3_endpoint:
        raise StorageError(
            "STORAGE_BACKEND=minio requires STORAGE_S3_ENDPOINT (e.g. http://minio:9000)"
        )
    return S3Storage(
        settings.storage_s3_bucket,
        endpoint=settings.storage_s3_endpoint,
        access_key=settings.storage_s3_access_key,
        secret_key=settings.storage_s3_secret_key,
        region=settings.storage_s3_region,
    )
