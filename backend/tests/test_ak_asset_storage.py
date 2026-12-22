"""Tests for AK asset persistence: the ``ak_asset`` repository against a
rolled-back session, and ``S3ObjectStorage`` against botocore's ``Stubber``.

The fakes below are shared with ``test_ak_asset_endpoints.py``.
"""

import pytest

from app import schemas
from app.crud.ak_page import AkPageRepository
from app.infrastructure.malware import ScanResult
from app.infrastructure.storage.base import (
    ObjectNotFoundError,
    ObjectStorageError,
    StoredObject,
)


class FakeObjectStorage:
    """In-memory ``ObjectStorage``. Records puts so tests can assert on them."""

    def __init__(self, prefix: str = "ak") -> None:
        self.prefix = prefix
        self.objects: dict[str, StoredObject] = {}

    def full_key(self, key: str) -> str:
        key = key.lstrip("/")
        return key if key.startswith(f"{self.prefix}/") else f"{self.prefix}/{key}"

    def put(self, key, body, *, mime_type):
        full = self.full_key(key)
        self.objects[full] = StoredObject(
            key=full, body=body, mime_type=mime_type, byte_size=len(body)
        )

    def get(self, key):
        full = self.full_key(key)
        if full not in self.objects:
            raise ObjectNotFoundError(full)
        return self.objects[full]

    def exists(self, key):
        return self.full_key(key) in self.objects

    def delete(self, key):
        self.objects.pop(self.full_key(key), None)


class AcceptingScanner:
    """A ``MalwareScanner`` stand-in that passes everything."""

    def __init__(self) -> None:
        self.scanned: list[bytes] = []

    def scan(self, body: bytes) -> ScanResult:
        self.scanned.append(body)
        return ScanResult(clean=True, detail="ok")


class RejectingScanner:
    """A stand-in that reports everything as infected -- the fail-closed case."""

    def scan(self, body: bytes) -> ScanResult:  # noqa: ARG002
        return ScanResult(
            clean=False, detail="Het bestand bevat mogelijk schadelijke data.", signature="Test"
        )


@pytest.mark.integration
class TestAssetRepository:
    """``upsert_asset`` must not undo editorial curation on a re-run."""

    def test_upsert_refreshes_technical_fields(self, rollback_db):
        repo = AkPageRepository(rollback_db)
        item = schemas.AkAssetIn(
            storage_key="extern/example.org/x.png",
            original_path="https://example.org/x.png",
            filename="x.png",
            mime_type="image/png",
            byte_size=10,
            source_url="https://example.org/x.png",
        )
        repo.upsert_asset(item)

        updated, created = repo.upsert_asset(item.model_copy(update={"byte_size": 99, "width": 5}))

        assert created is False
        assert updated.byte_size == 99
        assert updated.width == 5

    def test_upsert_preserves_an_editors_alt_text(self, rollback_db):
        repo = AkPageRepository(rollback_db)
        item = schemas.AkAssetIn(
            storage_key="extern/example.org/y.png",
            original_path="https://example.org/y.png",
            filename="y.png",
            mime_type="image/png",
            byte_size=10,
            alt_text="image",
            alt_text_needs_review=True,
        )
        asset, _ = repo.upsert_asset(item)
        repo.update_asset(
            asset.id,
            schemas.AkAssetUpdatable(alt_text="Een echte beschrijving", is_decorative=False),
        )

        # The importer runs again with the same (useless) source alt text.
        again, created = repo.upsert_asset(item)

        assert created is False
        assert again.alt_text == "Een echte beschrijving"
        assert again.alt_text_needs_review is False

    @staticmethod
    def _asset(
        storage_key: str,
        *,
        alt_text: str | None,
        needs_review: bool = False,
        is_decorative: bool = False,
    ) -> schemas.AkAssetIn:
        return schemas.AkAssetIn(
            storage_key=storage_key,
            # Distinct per row: upsert_asset dedupes on original_path, so a
            # shared value would collapse these into one asset.
            original_path=storage_key,
            filename="f.png",
            mime_type="image/png",
            byte_size=1,
            alt_text=alt_text,
            alt_text_needs_review=needs_review,
            is_decorative=is_decorative,
        )

    def test_a_remote_format_change_updates_one_row_instead_of_duplicating(self, rollback_db):
        """Regression: found by a real migration run, not by reasoning.

        The derived storage key carries the detected extension, so a remote file
        that changes format produces a different key on the next run. Matching
        only on ``storage_key`` inserted a *second* row for the same source,
        after which ``get_asset_by_source_url`` had two rows to choose from and
        the "already migrated?" check became order-dependent.
        """
        repo = AkPageRepository(rollback_db)
        source = "https://github.com/user-attachments/assets/changes-format"

        as_png, created_png = repo.upsert_asset(
            schemas.AkAssetIn(
                storage_key="extern/github.com/changes-format.png",
                original_path=source,
                filename="changes-format.png",
                mime_type="image/png",
                byte_size=10,
                source_url=source,
                alt_text="image",
                alt_text_needs_review=True,
            )
        )
        assert created_png is True
        # An editor writes a proper description in the meantime.
        repo.update_asset(
            as_png.id,
            schemas.AkAssetUpdatable(alt_text="Een echte beschrijving", is_decorative=False),
        )

        # Next run: the same URL now serves a JPEG, so the key differs.
        as_jpg, created_jpg = repo.upsert_asset(
            schemas.AkAssetIn(
                storage_key="extern/github.com/changes-format.jpg",
                original_path=source,
                filename="changes-format.jpg",
                mime_type="image/jpeg",
                byte_size=20,
                source_url=source,
                alt_text="image",
                alt_text_needs_review=True,
            )
        )

        assert created_jpg is False, "a format change must not insert a second row"
        assert as_jpg.id == as_png.id
        assert as_jpg.storage_key == "extern/github.com/changes-format.jpg"
        assert as_jpg.mime_type == "image/jpeg"
        # And the editor's work survived the move.
        assert as_jpg.alt_text == "Een echte beschrijving"
        assert as_jpg.alt_text_needs_review is False

    def test_origin_lookup_is_deterministic(self, rollback_db):
        """Two rows can still share an origin from an older run; the lookup must
        not pick between them arbitrarily.
        """
        repo = AkPageRepository(rollback_db)
        source = "https://github.com/user-attachments/assets/two-rows"

        def row(storage_key: str) -> schemas.AkAssetIn:
            return schemas.AkAssetIn(
                storage_key=storage_key,
                original_path=source,
                filename="f.png",
                mime_type="image/png",
                byte_size=1,
                source_url=source,
            )

        # add_asset, not upsert_asset: this reproduces the pre-fix state where
        # two rows already share a source_url.
        repo.add_asset(row("extern/github.com/two-rows-a.png"))
        newer = repo.add_asset(row("extern/github.com/two-rows-b.png"))

        for _ in range(3):
            found = repo.get_asset_by_original_path(source)
            assert found is not None
            assert found.storage_key == newer.storage_key

    def test_needs_attention_covers_both_missing_and_flagged(self, rollback_db):
        repo = AkPageRepository(rollback_db)
        repo.upsert_asset(self._asset("t/missing.png", alt_text=None))
        repo.upsert_asset(self._asset("t/flagged.png", alt_text="image", needs_review=True))
        repo.upsert_asset(self._asset("t/fine.png", alt_text="Een beschrijving"))
        repo.upsert_asset(self._asset("t/decorative.png", alt_text=None, is_decorative=True))

        keys = {a.storage_key for a in repo.get_assets(needs_attention_only=True)}

        assert "t/missing.png" in keys
        assert "t/flagged.png" in keys
        assert "t/fine.png" not in keys
        assert "t/decorative.png" not in keys


# -- S3ObjectStorage, via botocore's Stubber ----------------------------------


class TestS3ObjectStorage:
    """Verifies the boto3 call shapes without a bucket.

    A real MinIO round-trip is **not** covered: Docker is not available in
    every dev environment. That check stays manual --
    ``docker compose up minio minio-init`` then run the importer.
    """

    def _storage(self):
        from botocore.stub import Stubber

        from app.core.settings import ObjectStorage as Settings
        from app.infrastructure.storage.s3 import S3ObjectStorage

        storage = S3ObjectStorage(
            Settings(
                minio_endpoint_url="http://localhost:9000",
                minio_access_key="key",
                minio_secret_key="secret",
                minio_bucket="algreg-media",
                minio_prefix="ak",
            )
        )
        client = storage._get_client()
        return storage, Stubber(client)

    def test_put_sends_the_prefixed_key_and_content_type(self):
        storage, stubber = self._storage()
        stubber.add_response(
            "put_object",
            {},
            {
                "Bucket": "algreg-media",
                "Key": "ak/extern/github.com/x.png",
                "Body": b"bytes",
                "ContentType": "image/png",
            },
        )

        with stubber:
            storage.put("extern/github.com/x.png", b"bytes", mime_type="image/png")

        stubber.assert_no_pending_responses()

    def test_get_returns_the_body(self):
        import io

        storage, stubber = self._storage()
        stubber.add_response(
            "get_object",
            {"Body": io.BytesIO(b"bytes"), "ContentType": "image/png"},
            {"Bucket": "algreg-media", "Key": "ak/x.png"},
        )

        with stubber:
            stored = storage.get("x.png")

        assert stored.body == b"bytes"
        assert stored.mime_type == "image/png"
        assert stored.byte_size == 5

    def test_get_maps_a_missing_key_to_object_not_found(self):
        storage, stubber = self._storage()
        stubber.add_client_error("get_object", service_error_code="NoSuchKey", http_status_code=404)

        with stubber, pytest.raises(ObjectNotFoundError):
            storage.get("x.png")

    def test_get_maps_any_other_error_to_object_storage_error(self):
        storage, stubber = self._storage()
        stubber.add_client_error(
            "get_object", service_error_code="AccessDenied", http_status_code=403
        )

        with stubber, pytest.raises(ObjectStorageError) as excinfo:
            storage.get("x.png")

        assert not isinstance(excinfo.value, ObjectNotFoundError)

    def test_exists_is_false_rather_than_raising_for_a_missing_key(self):
        storage, stubber = self._storage()
        stubber.add_client_error("head_object", service_error_code="404", http_status_code=404)

        with stubber:
            assert storage.exists("x.png") is False

    def test_unconfigured_storage_raises_a_named_error(self):
        from app.core.settings import ObjectStorage as Settings
        from app.infrastructure.storage.s3 import S3ObjectStorage

        storage = S3ObjectStorage(Settings(minio_endpoint_url="", minio_access_key=""))

        with pytest.raises(ObjectStorageError, match="not configured"):
            storage.put("x.png", b"x", mime_type="image/png")
