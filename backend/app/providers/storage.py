"""Storage provider interface + local-filesystem implementation.

Cloud swap-point: later add an S3Provider with the same interface.
"""
from __future__ import annotations

import shutil
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

from app.config import settings


class StorageProvider(ABC):
    @abstractmethod
    def save(self, data: bytes, *, filename: str) -> str:
        """Persist bytes; return an opaque storage key."""

    @abstractmethod
    def path_for(self, key: str) -> str:
        """Return a local path usable for reading (S3 impl would download/sign)."""


class LocalStorage(StorageProvider):
    def __init__(self, base_dir: str | None = None) -> None:
        base = Path(base_dir or settings.storage_dir) / "uploads"
        base.mkdir(parents=True, exist_ok=True)
        self._base = base

    def save(self, data: bytes, *, filename: str) -> str:
        suffix = Path(filename).suffix
        key = f"{uuid.uuid4().hex}{suffix}"
        (self._base / key).write_bytes(data)
        return key

    def path_for(self, key: str) -> str:
        return str(self._base / key)


_storage: StorageProvider | None = None


def get_storage() -> StorageProvider:
    global _storage
    if _storage is None:
        _storage = LocalStorage()
    return _storage
