"""Object storage abstraction (build plan §8).

The app talks to ``StorageBackend`` only; concrete backends are selected by
``STORAGE_BACKEND`` config (12-factor, same app code for self-host and cloud).
Phase 2 ships the local volume backend used by the API-served media route;
minio/s3 implementations land with the Phase 5 cloud hardening (§11).

Media is private (per-workspace photos), so nothing here serves files by
itself: keys are opaque strings like ``photos/<uuid>.jpg`` and the API
authorizes each access (completions router) before calling ``get``.
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import NoReturn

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


class UnconfiguredBackend(StorageBackend):
    """Placeholder for minio/s3: interface exists (§8), execution is Phase 5 (§11)."""

    def __init__(self, name: str) -> None:
        self.name = name

    def _raise(self) -> NoReturn:
        raise NotImplementedError(
            f"STORAGE_BACKEND={self.name} is designed but not implemented yet; "
            "it lands with Phase 5 cloud hardening (build plan §11). "
            "Use STORAGE_BACKEND=local for self-hosted deployments."
        )

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        self._raise()

    async def get(self, key: str) -> bytes:
        self._raise()

    async def delete(self, key: str) -> None:
        self._raise()


def get_storage() -> StorageBackend:
    """Factory: the backend selected by settings, created per call (cheap)."""
    settings = get_settings()
    if settings.storage_backend == "local":
        return LocalStorage(settings.storage_local_dir)
    return UnconfiguredBackend(settings.storage_backend)
