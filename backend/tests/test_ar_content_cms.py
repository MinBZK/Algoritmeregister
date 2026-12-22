"""Integration tests for the AR static-content CMS write path (brok 4.4).

Real DB session (``@pytest.mark.integration``), same pattern as
``test_ak_page_cms.py``.
"""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import schemas
from app.controllers import ar_content as ar_content_controller
from app.crud.ar_content import ArContentRepository
from app.main import app
from app.middleware.middleware import get_db
from tests.conftest import delete_ar_test_groups


def require[T](value: T | None) -> T:
    """Narrowt de Optional van de repo; in deze tests bestaat de rij altijd."""
    assert value is not None
    return value


@pytest.mark.integration
class TestArContentCmsWrites:
    @classmethod
    def setup_class(cls) -> None:
        cls.session = next(get_db())
        cls.repo = ArContentRepository(cls.session)

    @classmethod
    def teardown_class(cls) -> None:
        delete_ar_test_groups(cls.session)
        cls.session.commit()
        cls.session.close()

    def _make_group(self, key_suffix: str) -> schemas.ArContentGroupDB:
        group = self.repo.add(schemas.ArContentGroupIn(group_key=f"test-ar-{key_suffix}"))
        self.session.commit()
        return group

    def _make_field(
        self, group: schemas.ArContentGroupDB, field_key: str = "content", *, is_html: bool = True
    ) -> schemas.ArContentFieldDB:
        field = self.repo.add_field(
            schemas.ArContentFieldIn(
                group_id=group.id, field_key=field_key, language="nl", is_html=is_html
            )
        )
        revision = self.repo.add_revision(field.id, "<p>Origineel</p>" if is_html else "Origineel")
        self.repo.publish_revision(field.id, revision.id)
        self.session.commit()
        return require(self.repo.get_field_by_id(field.id))

    def test_save_revision_increments_and_does_not_touch_published(self):
        group = self._make_group("save-increment")
        field = self._make_field(group)

        result = ar_content_controller.save_revision(
            self.session,
            field.id,
            schemas.ArContentRevisionSaveIn(body="<p>Concept</p>", base_revision_number=1),
            edited_by="redacteur",
        )

        assert require(result.latest_revision).revision_number == 2
        assert result.published_revision_number == 1
        # Saving a draft must not change what a visitor sees.
        tree = self.repo.get_published_content_tree()
        assert tree["nl"][group.group_key]["content"] == "<p>Origineel</p>"

    def test_save_revision_rejects_stale_base_revision_number(self):
        group = self._make_group("save-conflict")
        field = self._make_field(group)

        ar_content_controller.save_revision(
            self.session,
            field.id,
            schemas.ArContentRevisionSaveIn(body="<p>Eerste</p>", base_revision_number=1),
            edited_by="redacteur-a",
        )

        with pytest.raises(HTTPException) as exc:
            ar_content_controller.save_revision(
                self.session,
                field.id,
                schemas.ArContentRevisionSaveIn(body="<p>Tweede</p>", base_revision_number=1),
                edited_by="redacteur-b",
            )

        assert exc.value.status_code == 409
        assert "AR_REVISION_CONFLICT" in exc.value.detail

    def test_publish_moves_the_pointer(self):
        group = self._make_group("publish")
        field = self._make_field(group)
        draft = ar_content_controller.save_revision(
            self.session,
            field.id,
            schemas.ArContentRevisionSaveIn(body="<p>Nieuw</p>", base_revision_number=1),
            edited_by="redacteur",
        )

        ar_content_controller.publish_revision(
            self.session,
            field.id,
            schemas.ArContentPublishIn(revision_id=require(draft.latest_revision).id),
        )

        tree = self.repo.get_published_content_tree()
        assert tree["nl"][group.group_key]["content"] == "<p>Nieuw</p>"

    def test_publishing_an_older_revision_clones_into_a_new_latest(self):
        """Rollback-safety: publishing a non-latest revision must not leave
        the editor staring at the newer draft it just rolled back.
        """
        group = self._make_group("rollback")
        field = self._make_field(group)
        original_revision_id = require(field.published_revision_id)

        draft = ar_content_controller.save_revision(
            self.session,
            field.id,
            schemas.ArContentRevisionSaveIn(body="<p>Nieuw</p>", base_revision_number=1),
            edited_by="redacteur",
        )
        ar_content_controller.publish_revision(
            self.session,
            field.id,
            schemas.ArContentPublishIn(revision_id=require(draft.latest_revision).id),
        )

        result = ar_content_controller.publish_revision(
            self.session, field.id, schemas.ArContentPublishIn(revision_id=original_revision_id)
        )

        latest = require(result.latest_revision)
        assert latest.revision_number == 3
        assert latest.body == "<p>Origineel</p>"
        assert result.published_revision_id == latest.id

    def test_rich_field_keeps_allowed_markup_strips_script(self):
        group = self._make_group("rich-sanitize")
        field = self._make_field(group, is_html=True)

        result = ar_content_controller.save_revision(
            self.session,
            field.id,
            schemas.ArContentRevisionSaveIn(
                body="<p>ok</p><script>evil()</script>", base_revision_number=1
            ),
            edited_by="redacteur",
        )

        assert "<p>ok</p>" in require(result.latest_revision).body
        assert "script" not in require(result.latest_revision).body.lower()

    def test_plain_field_strips_all_markup(self):
        group = self._make_group("plain-sanitize")
        field = self._make_field(group, is_html=False)

        result = ar_content_controller.save_revision(
            self.session,
            field.id,
            schemas.ArContentRevisionSaveIn(body="<p>titel</p>", base_revision_number=1),
            edited_by="redacteur",
        )

        assert "<p>" not in require(result.latest_revision).body
        assert "titel" in require(result.latest_revision).body

    def test_href_and_src_survive_a_save_on_a_rich_field(self):
        """Regression test for the sanitize_html() safe_attrs bug: without
        the fix, every href/src would be silently stripped on first save.
        """
        group = self._make_group("attrs-survive")
        field = self._make_field(group, is_html=True)

        result = ar_content_controller.save_revision(
            self.session,
            field.id,
            schemas.ArContentRevisionSaveIn(
                body='<p><a href="https://example.com" onclick="evil()">link</a>'
                '<img src="x.png" alt="x"></p>',
                base_revision_number=1,
            ),
            edited_by="redacteur",
        )

        assert 'href="https://example.com"' in require(result.latest_revision).body
        assert 'src="x.png"' in require(result.latest_revision).body
        assert "onclick" not in require(result.latest_revision).body

    def test_published_content_tree_is_dutch_only(self):
        group = self._make_group("tree-languages")
        self._make_field(group)

        tree = self.repo.get_published_content_tree()

        assert set(tree.keys()) == {"nl"}
        assert group.group_key in tree["nl"]

    def test_overview_flags_unpublished_changes(self):
        group = self._make_group("overview")
        field = self._make_field(group)

        overview = self.repo.get_overview()
        row = next(r for r in overview if r.field_id == field.id)
        assert row.group_id == group.id
        assert row.is_published is True
        assert row.has_unpublished_changes is False

        ar_content_controller.save_revision(
            self.session,
            field.id,
            schemas.ArContentRevisionSaveIn(body="<p>Concept</p>", base_revision_number=1),
            edited_by="redacteur",
        )

        overview = self.repo.get_overview()
        row = next(r for r in overview if r.field_id == field.id)
        assert row.has_unpublished_changes is True

    def test_unknown_field_raises_404(self):
        with pytest.raises(HTTPException) as exc:
            ar_content_controller.get_field_for_editing(self.session, 999_999)
        assert exc.value.status_code == 404


@pytest.mark.integration
class TestArContentGroupAndFieldManagement:
    @classmethod
    def setup_class(cls) -> None:
        cls.session = next(get_db())
        cls.repo = ArContentRepository(cls.session)

    @classmethod
    def teardown_class(cls) -> None:
        delete_ar_test_groups(cls.session)
        cls.session.commit()
        cls.session.close()

    def test_create_group_then_create_field(self):
        group = ar_content_controller.create_group(
            self.session, schemas.ArContentGroupCreateIn(group_key="test-ar-nieuw", description="d")
        )

        field = ar_content_controller.create_field(
            self.session,
            group.id,
            schemas.ArContentFieldCreateIn(field_key="content", is_html=True, body="<p>eerste</p>"),
            edited_by="redacteur",
        )

        latest = require(field.latest_revision)
        assert latest.revision_number == 1
        assert field.published_revision_id == latest.id
        assert latest.body == "<p>eerste</p>"

    def test_create_rich_field_without_first_text(self):
        group = ar_content_controller.create_group(
            self.session, schemas.ArContentGroupCreateIn(group_key="test-ar-leeg")
        )

        field = ar_content_controller.create_field(
            self.session,
            group.id,
            schemas.ArContentFieldCreateIn(field_key="content", is_html=True, body=""),
        )

        latest = require(field.latest_revision)
        assert field.published_revision_id == latest.id
        assert latest.body == ""

    def test_quill_bullet_list_is_stored_as_ul(self):
        group = ar_content_controller.create_group(
            self.session, schemas.ArContentGroupCreateIn(group_key="test-ar-opsomming")
        )

        field = ar_content_controller.create_field(
            self.session,
            group.id,
            schemas.ArContentFieldCreateIn(
                field_key="content",
                is_html=True,
                body='<ol><li data-list="bullet">a</li><li data-list="bullet">b</li></ol>',
            ),
        )

        assert require(field.latest_revision).body == "<ul><li>a</li><li>b</li></ul>"

    def test_create_group_rejects_duplicate_key(self):
        ar_content_controller.create_group(
            self.session, schemas.ArContentGroupCreateIn(group_key="test-ar-dup")
        )

        with pytest.raises(HTTPException) as exc:
            ar_content_controller.create_group(
                self.session, schemas.ArContentGroupCreateIn(group_key="test-ar-dup")
            )
        assert exc.value.status_code == 409

    def test_create_field_rejects_duplicate_key_in_same_group(self):
        group = ar_content_controller.create_group(
            self.session, schemas.ArContentGroupCreateIn(group_key="test-ar-dup-field")
        )
        ar_content_controller.create_field(
            self.session,
            group.id,
            schemas.ArContentFieldCreateIn(field_key="content", is_html=False, body="a"),
        )

        with pytest.raises(HTTPException) as exc:
            ar_content_controller.create_field(
                self.session,
                group.id,
                schemas.ArContentFieldCreateIn(field_key="content", is_html=False, body="b"),
            )
        assert exc.value.status_code == 409

    def test_delete_group_with_fields_is_rejected(self):
        group = ar_content_controller.create_group(
            self.session, schemas.ArContentGroupCreateIn(group_key="test-ar-nonempty")
        )
        ar_content_controller.create_field(
            self.session,
            group.id,
            schemas.ArContentFieldCreateIn(field_key="content", is_html=False, body="a"),
        )

        with pytest.raises(HTTPException) as exc:
            ar_content_controller.delete_group(self.session, group.id)
        assert exc.value.status_code == 409
        assert "AR_GROUP_HAS_FIELDS" in exc.value.detail

    def test_delete_field_then_empty_group_can_be_deleted(self):
        group = ar_content_controller.create_group(
            self.session, schemas.ArContentGroupCreateIn(group_key="test-ar-delete-flow")
        )
        field = ar_content_controller.create_field(
            self.session,
            group.id,
            schemas.ArContentFieldCreateIn(field_key="content", is_html=False, body="a"),
        )

        ar_content_controller.delete_field(self.session, field.id)
        assert self.repo.get_field_by_id(field.id) is None

        ar_content_controller.delete_group(self.session, group.id)
        assert self.repo.get_group(group.id) is None

    def test_update_group_changes_description_only(self):
        group = ar_content_controller.create_group(
            self.session,
            schemas.ArContentGroupCreateIn(group_key="test-ar-update", description="oud"),
        )

        updated = ar_content_controller.update_group(
            self.session, group.id, schemas.ArContentGroupUpdateIn(description="nieuw")
        )

        assert updated.group_key == "test-ar-update"
        assert updated.description == "nieuw"


@pytest.mark.integration
class TestArContentCmsEndpoints:
    """Over real HTTP, so the router wiring itself is covered.

    Auth is off in the test session (``ENABLE_AUTH=False`` in conftest.py).
    """

    @classmethod
    def setup_class(cls) -> None:
        cls.client = TestClient(app)
        cls.session = next(get_db())
        cls.repo = ArContentRepository(cls.session)

        cls.group = cls.repo.add(schemas.ArContentGroupIn(group_key="test-ar-http"))
        cls.field = cls.repo.add_field(
            schemas.ArContentFieldIn(
                group_id=cls.group.id, field_key="content", language="nl", is_html=True
            )
        )
        revision = cls.repo.add_revision(cls.field.id, "<p>HTTP</p>")
        cls.repo.publish_revision(cls.field.id, revision.id)
        cls.session.commit()

    @classmethod
    def teardown_class(cls) -> None:
        delete_ar_test_groups(cls.session)
        cls.session.commit()
        cls.session.close()

    def test_get_overview_returns_the_group(self):
        response = self.client.get("/aanleverapi/cms/ar/content")

        assert response.status_code == 200
        keys = [(row["group_key"], row["field_key"]) for row in response.json()]
        assert ("test-ar-http", "content") in keys

    def test_get_field_returns_latest_revision(self):
        response = self.client.get(f"/aanleverapi/cms/ar/content/{self.field.id}")

        assert response.status_code == 200
        body = response.json()
        assert body["group_key"] == "test-ar-http"
        assert body["latest_revision"]["body"] == "<p>HTTP</p>"
        assert body["published_revision_number"] == 1

    def test_save_then_publish_over_http(self):
        save_response = self.client.post(
            f"/aanleverapi/cms/ar/content/{self.field.id}/revisions",
            json={"body": "<p>Concept via HTTP</p>", "base_revision_number": 1},
        )
        assert save_response.status_code == 200
        new_revision_id = save_response.json()["latest_revision"]["id"]

        publish_response = self.client.post(
            f"/aanleverapi/cms/ar/content/{self.field.id}/publish",
            json={"revision_id": new_revision_id},
        )
        assert publish_response.status_code == 200
        assert publish_response.json()["published_revision_number"] == 2
