"""Object-storage infrastructure."""

from __future__ import annotations

from functools import lru_cache

from .base import (  # noqa: F401
    ObjectNotFoundError,
    ObjectStorage,
    ObjectStorageError,
    StoredObject,
)
from .s3 import S3ObjectStorage


@lru_cache(maxsize=1)
def get_object_storage() -> S3ObjectStorage:
    return S3ObjectStorage()
