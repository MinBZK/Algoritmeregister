"""S3-compatible (MinIO) implementation of ``ObjectStorage``."""

from __future__ import annotations

import threading
from typing import BinaryIO, Protocol, TypedDict

from app.core.settings import ObjectStorage as ObjectStorageSettings
from app.infrastructure.storage.base import (
    ObjectNotFoundError,
    ObjectStorageError,
    StoredObject,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)

_NOT_FOUND_CODES = {"NoSuchKey", "NoSuchBucket", "404", "NotFound"}


class _StreamingBody(Protocol):
    def read(self) -> bytes: ...


class _GetObjectResponse(TypedDict, total=False):
    Body: _StreamingBody
    ContentType: str | None


class _S3Client(Protocol):
    """The slice of the boto3 S3 client this module actually uses.

    boto3 builds its clients at runtime from JSON service models and ships no
    type information, so the alternative is an untyped client. Stating the four
    calls we depend on keeps the boundary explicit.
    """

    def put_object(
        self, *, Bucket: str, Key: str, Body: bytes | BinaryIO, ContentType: str
    ) -> object: ...

    def get_object(self, *, Bucket: str, Key: str) -> _GetObjectResponse: ...

    def head_object(self, *, Bucket: str, Key: str) -> object: ...

    def delete_object(self, *, Bucket: str, Key: str) -> object: ...


class S3ObjectStorage:
    """``ObjectStorage`` backed by a MinIO/S3 bucket."""

    def __init__(self, settings: ObjectStorageSettings | None = None) -> None:
        self._settings = settings or ObjectStorageSettings()
        self._client: _S3Client | None = None
        self._lock = threading.Lock()

    @property
    def prefix(self) -> str:
        return self._settings.minio_prefix.strip("/")

    def full_key(self, key: str) -> str:
        """Prepend the prefix, unless the key already carries it."""
        key = key.lstrip("/")
        if not self.prefix:
            return key
        return (
            key
            if key == self.prefix or key.startswith(f"{self.prefix}/")
            else f"{self.prefix}/{key}"
        )

    def _get_client(self) -> _S3Client:
        if self._client is not None:
            return self._client

        with self._lock:
            if self._client is not None:  # another thread won the race
                return self._client

            if not self._settings.is_configured:
                raise ObjectStorageError(
                    "Object storage is not configured — set MINIO_ENDPOINT_URL, "
                    "MINIO_ACCESS_KEY, MINIO_SECRET_KEY and MINIO_BUCKET "
                    "(see backend/.env.dummy)."
                )

            import boto3
            from botocore.config import Config

            config = Config(
                signature_version="s3v4",
                # Path style is mandatory against MinIO; virtual-host style
                # would resolve <bucket>.<host>, which does not exist.
                s3={"addressing_style": "path"},
                retries={"max_attempts": 3, "mode": "standard"},
            )
            self._client = boto3.client(
                "s3",
                endpoint_url=self._settings.minio_endpoint_url,
                region_name=self._settings.minio_region,
                aws_access_key_id=self._settings.minio_access_key.get_secret_value(),
                aws_secret_access_key=self._settings.minio_secret_key.get_secret_value(),
                config=config,
            )
            logger.info(
                "Object storage client created for bucket %r at %s",
                self._settings.minio_bucket,
                self._settings.minio_endpoint_url,
            )
            return self._client

    def _is_not_found(self, exc: Exception) -> bool:
        code = getattr(exc, "response", {}).get("Error", {}).get("Code")
        return str(code) in _NOT_FOUND_CODES

    def put(self, key: str, body: bytes | BinaryIO, *, mime_type: str) -> None:
        from botocore.exceptions import BotoCoreError, ClientError

        full = self.full_key(key)
        try:
            self._get_client().put_object(
                Bucket=self._settings.minio_bucket,
                Key=full,
                Body=body,
                ContentType=mime_type,
            )
        except (ClientError, BotoCoreError) as e:
            raise ObjectStorageError(f"Could not write {full!r}: {e}") from e

    def get(self, key: str) -> StoredObject:
        from botocore.exceptions import BotoCoreError, ClientError

        full = self.full_key(key)
        try:
            response = self._get_client().get_object(Bucket=self._settings.minio_bucket, Key=full)
            body = response["Body"].read()
        except (ClientError, BotoCoreError) as e:
            if self._is_not_found(e):
                raise ObjectNotFoundError(f"No object at {full!r}") from e
            raise ObjectStorageError(f"Could not read {full!r}: {e}") from e

        return StoredObject(
            key=full,
            body=body,
            mime_type=response.get("ContentType") or "application/octet-stream",
            byte_size=len(body),
        )

    def exists(self, key: str) -> bool:
        from botocore.exceptions import BotoCoreError, ClientError

        full = self.full_key(key)
        try:
            self._get_client().head_object(Bucket=self._settings.minio_bucket, Key=full)
            return True
        except (ClientError, BotoCoreError) as e:
            if self._is_not_found(e):
                return False
            raise ObjectStorageError(f"Could not stat {full!r}: {e}") from e

    def delete(self, key: str) -> None:
        from botocore.exceptions import BotoCoreError, ClientError

        full = self.full_key(key)
        try:
            self._get_client().delete_object(Bucket=self._settings.minio_bucket, Key=full)
        except (ClientError, BotoCoreError) as e:
            raise ObjectStorageError(f"Could not delete {full!r}: {e}") from e
