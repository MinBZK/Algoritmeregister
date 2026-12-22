"""Tests for scripts/import_ar_content.py against a small fixture (not the
full production export) -- real DB session, same pattern as
test_ak_page_cms.py.

Each test uses its own unique group_key (test-ar-import-<name>) -- there is
no per-test rollback here (only a class-level teardown), so reusing one
group_key across methods would leak revisions/state between tests exactly
like a shared mutable page would in test_ak_page_cms.py.
"""

import json

import pytest

from app.crud.ar_content import ArContentRepository
from app.middleware.middleware import get_db
from scripts.import_ar_content import import_content
from tests.conftest import delete_ar_test_groups


def require[T](value: T | None) -> T:
    """Narrowt de Optional van de repo; in deze tests bestaat de rij altijd."""
    assert value is not None
    return value


def _fixture(group_key: str, *, content: str = "<p>ok</p><script>evil()</script>") -> dict:
    return {
        "nl": {group_key: {"content": content, "title-tag": "Kale titel"}},
        "en": {group_key: {"content": "<p>ok en</p>", "title-tag": "Plain title"}},
    }


@pytest.mark.integration
class TestImportArContent:
    @classmethod
    def setup_class(cls) -> None:
        cls.session = next(get_db())
        cls.repo = ArContentRepository(cls.session)

    @classmethod
    def teardown_class(cls) -> None:
        delete_ar_test_groups(cls.session)
        cls.session.commit()
        cls.session.close()

    def _write_fixture(self, tmp_path, data: dict) -> str:
        path = tmp_path / "fixture.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def test_imports_group_field_and_revision(self, tmp_path):
        source = self._write_fixture(tmp_path, _fixture("test-ar-import-basic"))

        stats = import_content(self.session, source, languages=["nl"])
        self.session.commit()

        assert stats["groups_created"] == 1
        assert stats["fields_created"] == 2
        assert stats["revisions_written"] == 2

        group = self.repo.get_group_by_key("test-ar-import-basic")
        assert group is not None
        content_field = self.repo.get_field(group.id, "content", "nl")
        assert content_field is not None
        assert content_field.published_revision_id is not None

    def test_unclassified_pair_defaults_to_plain_and_strips_everything(self, tmp_path):
        """This fixture's (group, field) pair is not in RICH_TEXT_FIELDS --
        the safe default is plain text, stripping ALL markup including
        <script> and <p> alike. This is what protects an editor from an
        unclassified field accidentally keeping raw HTML.
        """
        source = self._write_fixture(tmp_path, _fixture("test-ar-import-unclassified"))
        import_content(self.session, source, languages=["nl"])
        self.session.commit()

        group = require(self.repo.get_group_by_key("test-ar-import-unclassified"))
        content_field = require(self.repo.get_field(group.id, "content", "nl"))
        assert content_field.is_html is False
        revision = require(
            self.repo.get_revision_by_id(require(content_field.published_revision_id))
        )
        assert "<p>" not in revision.body
        assert "script" not in revision.body.lower()
        assert "ok" in revision.body

    def test_classified_rich_pair_keeps_allowed_markup(self, tmp_path, monkeypatch):
        """With the (group, field) pair classified as rich (monkeypatched
        here, since the real RICH_TEXT_FIELDS table only knows the actual
        migrated corpus), sanitize_html -- not strip_html -- runs, so
        allowed tags survive while <script> is still stripped.
        """
        import scripts.import_ar_content as import_module

        monkeypatch.setattr(import_module, "is_rich_field", lambda group, field: field == "content")
        source = self._write_fixture(tmp_path, _fixture("test-ar-import-rich"))

        import_content(self.session, source, languages=["nl"])
        self.session.commit()

        group = require(self.repo.get_group_by_key("test-ar-import-rich"))
        content_field = require(self.repo.get_field(group.id, "content", "nl"))
        assert content_field.is_html is True
        revision = require(
            self.repo.get_revision_by_id(require(content_field.published_revision_id))
        )
        assert "<p>ok</p>" in revision.body
        assert "script" not in revision.body.lower()

    def test_plain_field_is_stripped_and_classified_correctly(self, tmp_path):
        source = self._write_fixture(tmp_path, _fixture("test-ar-import-plain"))
        import_content(self.session, source, languages=["nl"])
        self.session.commit()

        group = require(self.repo.get_group_by_key("test-ar-import-plain"))
        title_field = require(self.repo.get_field(group.id, "title-tag", "nl"))
        assert title_field.is_html is False
        revision = require(self.repo.get_revision_by_id(require(title_field.published_revision_id)))
        assert revision.body == "Kale titel"

    def test_only_requested_languages_are_imported(self, tmp_path):
        source = self._write_fixture(tmp_path, _fixture("test-ar-import-lang"))

        import_content(self.session, source, languages=["nl"])
        self.session.commit()

        group = require(self.repo.get_group_by_key("test-ar-import-lang"))
        assert self.repo.get_field(group.id, "content", "en") is None

    def test_rerun_with_unchanged_fixture_writes_nothing(self, tmp_path):
        source = self._write_fixture(tmp_path, _fixture("test-ar-import-idempotent"))
        import_content(self.session, source, languages=["nl"])
        self.session.commit()

        stats = import_content(self.session, source, languages=["nl"])
        self.session.commit()

        assert stats["groups_created"] == 0
        assert stats["fields_created"] == 0
        assert stats["revisions_written"] == 0
        assert stats["revisions_unchanged"] == 2

    def test_rerun_with_one_changed_field_writes_only_that_revision(self, tmp_path):
        group_key = "test-ar-import-changed"
        source = self._write_fixture(tmp_path, _fixture(group_key))
        import_content(self.session, source, languages=["nl"])
        self.session.commit()

        source2 = self._write_fixture(tmp_path, _fixture(group_key, content="<p>gewijzigd</p>"))

        stats = import_content(self.session, source2, languages=["nl"])
        self.session.commit()

        assert stats["revisions_written"] == 1
        assert stats["revisions_unchanged"] == 1

        group = require(self.repo.get_group_by_key(group_key))
        content_field = require(self.repo.get_field(group.id, "content", "nl"))
        history = self.repo.list_revisions(content_field.id)
        assert len(history) == 2
