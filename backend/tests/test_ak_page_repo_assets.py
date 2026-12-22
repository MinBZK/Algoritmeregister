"""`AkPageRepository`'s asset-table CRUD (`app/crud/ak_page.py` lines
1252-1381) was almost entirely untested, including `upsert_asset`'s
origin-fallback branch (a re-encoded file gets a new storage_key but keeps
its row, keyed by `original_path` instead) and the "editorial fields are
never overwritten" contract. `rollback_db` savepoint session.
"""

from typing import Any

import pytest

from app import schemas
from app.crud.ak_page import AkPageRepository


@pytest.fixture
def repo(rollback_db):
    return AkPageRepository(rollback_db)


def asset_in(storage_key: str, original_path: str = "", **overrides: Any) -> schemas.AkAssetIn:
    defaults: dict[str, Any] = {
        "storage_key": storage_key,
        "original_path": original_path or f"https://example.com/{storage_key}",
        "filename": "x.png",
        "mime_type": "image/png",
        "byte_size": 1024,
    }
    defaults.update(overrides)
    return schemas.AkAssetIn(**defaults)


class TestAddAndGetAsset:
    def test_add_and_get_by_id(self, repo):
        created = repo.add_asset(asset_in("test-assets/a.png"))

        fetched = repo.get_asset(created.id)

        assert fetched is not None
        assert fetched.storage_key == "test-assets/a.png"

    def test_get_asset_returns_none_for_an_unknown_id(self, repo):
        assert repo.get_asset(999999) is None

    def test_get_by_storage_key(self, repo):
        repo.add_asset(asset_in("test-assets/b.png"))

        found = repo.get_asset_by_storage_key("test-assets/b.png")

        assert found is not None

    def test_get_by_storage_key_returns_none_when_absent(self, repo):
        assert repo.get_asset_by_storage_key("test-assets/does-not-exist.png") is None

    def test_get_by_original_path_prefers_the_newest_row(self, repo):
        origin = "https://example.com/test-assets/shared-origin.png"
        first = repo.add_asset(asset_in("test-assets/old-key.png", original_path=origin))
        second = repo.add_asset(asset_in("test-assets/new-key.png", original_path=origin))

        found = repo.get_asset_by_original_path(origin)

        assert found is not None
        assert found.id == second.id
        assert found.id != first.id

    def test_get_by_original_path_returns_none_when_absent(self, repo):
        assert repo.get_asset_by_original_path("https://example.com/never-seen.png") is None


class TestGetAssets:
    def test_lists_everything_by_default(self, repo):
        created = repo.add_asset(asset_in("test-assets/list-a.png"))

        assert created.id in [a.id for a in repo.get_assets()]

    def test_needs_attention_only_excludes_a_properly_described_asset(self, repo):
        repo.add_asset(
            asset_in("test-assets/described.png", alt_text="Een duidelijke beschrijving")
        )

        ids = [a.storage_key for a in repo.get_assets(needs_attention_only=True)]

        assert "test-assets/described.png" not in ids

    def test_needs_attention_only_includes_a_missing_alt_text(self, repo):
        repo.add_asset(asset_in("test-assets/missing-alt.png", alt_text=None))

        ids = [a.storage_key for a in repo.get_assets(needs_attention_only=True)]

        assert "test-assets/missing-alt.png" in ids

    def test_needs_attention_only_includes_an_alt_text_flagged_for_review(self, repo):
        repo.add_asset(
            asset_in(
                "test-assets/flagged.png",
                alt_text="image.png",
                alt_text_needs_review=True,
            )
        )

        ids = [a.storage_key for a in repo.get_assets(needs_attention_only=True)]

        assert "test-assets/flagged.png" in ids

    def test_needs_attention_only_excludes_decorative_images_without_alt_text(self, repo):
        repo.add_asset(asset_in("test-assets/decorative.png", alt_text=None, is_decorative=True))

        ids = [a.storage_key for a in repo.get_assets(needs_attention_only=True)]

        assert "test-assets/decorative.png" not in ids


class TestUpsertAsset:
    def test_creates_when_the_storage_key_is_new(self, repo):
        asset, created = repo.upsert_asset(asset_in("test-assets/upsert-new.png"))

        assert created is True
        assert asset.storage_key == "test-assets/upsert-new.png"

    def test_updates_metadata_when_the_storage_key_already_exists(self, repo):
        repo.add_asset(asset_in("test-assets/upsert-existing.png", filename="oud.png", byte_size=1))

        asset, created = repo.upsert_asset(
            asset_in("test-assets/upsert-existing.png", filename="nieuw.png", byte_size=2048)
        )

        assert created is False
        assert asset.filename == "nieuw.png"
        assert asset.byte_size == 2048

    def test_never_overwrites_editorial_fields_on_update(self, repo):
        repo.add_asset(
            asset_in(
                "test-assets/upsert-editorial.png",
                alt_text="Door redacteur geschreven",
                is_decorative=True,
            )
        )

        asset, _ = repo.upsert_asset(
            asset_in(
                "test-assets/upsert-editorial.png",
                alt_text="Zou overschrijven als het een bug was",
                is_decorative=False,
            )
        )

        assert asset.alt_text == "Door redacteur geschreven"
        assert asset.is_decorative is True

    def test_falls_back_to_original_path_when_the_format_changed(self, repo):
        origin = "https://example.com/test-assets/reencoded.gif"
        repo.add_asset(asset_in("test-assets/reencoded.gif", original_path=origin))

        asset, created = repo.upsert_asset(
            asset_in("test-assets/reencoded.png", original_path=origin)
        )

        # Same row (matched via original_path), not a second one -- its
        # storage_key just moved to the re-encoded file's new key.
        assert created is False
        assert asset.storage_key == "test-assets/reencoded.png"
        assert repo.get_asset_by_storage_key("test-assets/reencoded.gif") is None


class TestUpdateAsset:
    def test_applies_the_editors_change_and_clears_the_review_flag(self, repo):
        created = repo.add_asset(
            asset_in(
                "test-assets/update.png",
                alt_text="image.png",
                alt_text_needs_review=True,
            )
        )

        updated = repo.update_asset(
            created.id,
            schemas.AkAssetUpdatable(alt_text="Een duidelijke beschrijving", is_decorative=False),
        )

        assert updated is not None
        assert updated.alt_text == "Een duidelijke beschrijving"
        assert updated.alt_text_needs_review is False

    def test_returns_none_for_an_unknown_id(self, repo):
        result = repo.update_asset(
            999999, schemas.AkAssetUpdatable(alt_text="x", is_decorative=False)
        )

        assert result is None


class TestDeleteAsset:
    def test_delete_asset(self, repo):
        created = repo.add_asset(asset_in("test-assets/delete.png"))

        repo.delete_asset(created.id)

        assert repo.get_asset(created.id) is None

    def test_delete_asset_is_a_no_op_for_an_unknown_id(self, repo):
        repo.delete_asset(999999)  # must not raise
