"""Object-storage abstraction for the AK media library."""

from __future__ import annotations

from dataclasses import dataclass
from typing import BinaryIO, Protocol


class ObjectStorageError(RuntimeError):
    """Storage is unreachable, misconfigured, or refused the operation."""


class ObjectNotFoundError(ObjectStorageError):
    """No object at this key."""


@dataclass(frozen=True)
class StoredObject:
    key: str
    body: bytes
    mime_type: str
    byte_size: int


class ObjectStorage(Protocol):
    """Blob store. Keys are caller-chosen; never rewrite one you were handed."""

    def put(self, key: str, body: bytes | BinaryIO, *, mime_type: str) -> None: ...

    def get(self, key: str) -> StoredObject: ...

    def exists(self, key: str) -> bool: ...

    def delete(self, key: str) -> None: ...
