import datetime

import pytest
from fastapi import BackgroundTasks, HTTPException
from fastapi.testclient import TestClient

from app import models, schemas
from app.controllers import ak_page as ak_page_controller
from app.crud.ak_page import AkPageRepository
from app.domain.ak_content import AkPageRedirectReason, AkPageType
from app.main import app
from app.middleware.middleware import get_db
from tests.conftest import delete_ak_test_pages


def require[T](value: T | None) -> T:
    assert value is not None
    return value


@pytest.mark.integration
class TestAkPageCmsWrites:
    @classmethod
    def setup_class(cls) -> None:
        cls.session = next(get_db())
        cls.repo = AkPageRepository(cls.session)

    @classmethod
    def teardown_class(cls) -> None:
        delete_ak_test_pages(cls.session)
        cls.session.commit()
        cls.session.close()

    def _make_page(self, slug: str, *, publish: bool = True) -> schemas.AkPageDB:
        page, _ = self.repo.upsert_page(schemas.AkPageIn(slug=slug, page_type=AkPageType.PAGE))
        revision, _ = self.repo.upsert_revision_if_changed(
            page.id,
            schemas.AkPageRevisionUpdatable(title="Origineel", body="# Origineel"),
            edited_by="import_algoritmekader",
        )
        if publish:
            self.repo.publish_page(page.id, revision.id)
        self.session.commit()
        return page

    def test_create_revision_increments_revision_number(self):
        page = self._make_page("cms-increment")

        saved = self.repo.create_revision(
            page.id,
            schemas.AkRevisionSaveIn(title="Tweede", body="# Tweede", base_revision_number=1),
            edited_by="redacteur",
        )

        assert saved.revision_number == 2
        assert saved.edited_by == "redacteur"

    def test_title_only_change_still_writes_a_revision(self):
        page = self._make_page("cms-title-only")

        saved = self.repo.create_revision(
            page.id,
            schemas.AkRevisionSaveIn(
                title="Alleen de titel gewijzigd",
                body="# Origineel",  # byte-identical to the existing body
                base_revision_number=1,
            ),
            edited_by="redacteur",
        )

        assert saved.revision_number == 2
        assert saved.title == "Alleen de titel gewijzigd"

    def test_save_revision_marks_page_cms_owned(self):
        page = self._make_page("cms-ownership")
        assert page.cms_owned is False

        ak_page_controller.save_revision(
            self.session,
            page.id,
            schemas.AkRevisionSaveIn(title="Bewerkt", body="# Bewerkt", base_revision_number=1),
            edited_by="redacteur",
        )

        assert require(self.repo.get_by_path(page.path)).cms_owned is True
        assert page.id in self.repo.get_cms_owned_page_ids()

    def test_stale_base_revision_number_raises_409(self):
        page = self._make_page("cms-conflict")

        ak_page_controller.save_revision(
            self.session,
            page.id,
            schemas.AkRevisionSaveIn(title="Eerste", body="# A", base_revision_number=1),
            edited_by="redacteur-a",
        )

        # Second editor still thinks the page is at revision 1.
        with pytest.raises(HTTPException) as exc:
            ak_page_controller.save_revision(
                self.session,
                page.id,
                schemas.AkRevisionSaveIn(title="Tweede", body="# B", base_revision_number=1),
                edited_by="redacteur-b",
            )

        assert exc.value.status_code == 409
        assert "AK_REVISION_CONFLICT" in exc.value.detail

    def test_saving_a_draft_does_not_change_what_visitors_see(self):
        page = self._make_page("cms-draft-invisible")

        ak_page_controller.save_revision(
            self.session,
            page.id,
            schemas.AkRevisionSaveIn(title="Concept", body="# Concept", base_revision_number=1),
            edited_by="redacteur",
        )

        public = self.repo.get_page_with_content(page.path)
        assert public is not None
        assert public.title == "Origineel"
        assert public.body == "# Origineel"

    def test_publish_moves_the_pointer_and_renders(self):
        page = self._make_page("cms-publish")

        draft = ak_page_controller.save_revision(
            self.session,
            page.id,
            schemas.AkRevisionSaveIn(
                title="Nieuwe titel", body="# Nieuwe titel", base_revision_number=1
            ),
            edited_by="redacteur",
        )
        ak_page_controller.publish_revision(
            self.session, page.id, schemas.AkPublishIn(revision_id=draft.id), BackgroundTasks()
        )

        public = self.repo.get_page_with_content(page.path)
        assert public is not None
        assert public.title == "Nieuwe titel"
        assert public.body_html is not None
        assert "<h1" in public.body_html

    def test_publishing_an_older_revision_rolls_back(self):
        page = self._make_page("cms-rollback")
        original = require(require(self.repo.get_page_for_editing(page.id)).latest_revision)

        draft = ak_page_controller.save_revision(
            self.session,
            page.id,
            schemas.AkRevisionSaveIn(title="Nieuw", body="# Nieuw", base_revision_number=1),
            edited_by="redacteur",
        )
        ak_page_controller.publish_revision(
            self.session, page.id, schemas.AkPublishIn(revision_id=draft.id), BackgroundTasks()
        )
        ak_page_controller.publish_revision(
            self.session, page.id, schemas.AkPublishIn(revision_id=original.id), BackgroundTasks()
        )

        public = self.repo.get_page_with_content(page.path)
        assert public is not None
        assert public.title == "Origineel"

    def test_rollback_restores_the_old_content_as_a_new_latest_draft(self):
        page = self._make_page("cms-rollback-draft")
        original = require(require(self.repo.get_page_for_editing(page.id)).latest_revision)

        draft = ak_page_controller.save_revision(
            self.session,
            page.id,
            schemas.AkRevisionSaveIn(title="Nieuw", body="# Nieuw", base_revision_number=1),
            edited_by="redacteur",
        )
        ak_page_controller.publish_revision(
            self.session, page.id, schemas.AkPublishIn(revision_id=draft.id), BackgroundTasks()
        )

        result = ak_page_controller.publish_revision(
            self.session, page.id, schemas.AkPublishIn(revision_id=original.id), BackgroundTasks()
        )

        assert result.latest_revision is not None
        assert result.latest_revision.revision_number == 3
        assert result.latest_revision.title == "Origineel"
        assert result.latest_revision.body == "# Origineel"
        assert result.latest_revision.id == result.published_revision_id
        assert result.latest_revision.edit_comment == "Hersteld vanuit versie 1"

        history = self.repo.list_revisions(page.id)
        assert [r.revision_number for r in history] == [3, 2, 1]

    def test_publishing_the_latest_revision_does_not_duplicate_it(self):
        page = self._make_page("cms-publish-latest", publish=False)
        draft = require(require(self.repo.get_page_for_editing(page.id)).latest_revision)

        result = ak_page_controller.publish_revision(
            self.session, page.id, schemas.AkPublishIn(revision_id=draft.id), BackgroundTasks()
        )

        assert require(result.latest_revision).id == draft.id
        assert result.published_revision_id == draft.id
        assert len(self.repo.list_revisions(page.id)) == 1

    def test_publish_rejects_a_revision_of_another_page(self):
        page_a = self._make_page("cms-foreign-a")
        page_b = self._make_page("cms-foreign-b")
        foreign = require(require(self.repo.get_page_for_editing(page_b.id)).latest_revision)

        with pytest.raises(HTTPException) as exc:
            ak_page_controller.publish_revision(
                self.session,
                page_a.id,
                schemas.AkPublishIn(revision_id=foreign.id),
                BackgroundTasks(),
            )

        assert exc.value.status_code == 404

    def test_metadata_update_marks_cms_owned_without_a_revision(self):
        page = self._make_page("cms-metadata-only")
        before = len(self.repo.list_revisions(page.id))

        ak_page_controller.update_page_metadata(
            self.session,
            page.id,
            schemas.AkPageMetadataIn(slug=page.slug, hide_toc=True),
        )

        assert require(self.repo.get_by_path(page.path)).cms_owned is True
        assert len(self.repo.list_revisions(page.id)) == before

    def test_cms_tree_titles_unpublished_pages(self):
        page = self._make_page("cms-unpublished", publish=False)

        node = next(n for n in self.repo.get_cms_tree() if n.id == page.id)

        assert node.title == "Origineel"
        assert node.is_published is False

    def test_cms_tree_flags_unpublished_changes(self):
        page = self._make_page("cms-pending-changes")

        node = next(n for n in self.repo.get_cms_tree() if n.id == page.id)
        assert node.has_unpublished_changes is False

        ak_page_controller.save_revision(
            self.session,
            page.id,
            schemas.AkRevisionSaveIn(title="Concept", body="# C", base_revision_number=1),
            edited_by="redacteur",
        )

        node = next(n for n in self.repo.get_cms_tree() if n.id == page.id)
        assert node.has_unpublished_changes is True

    def test_cms_tree_carries_edit_and_publish_dates(self):
        published = self._make_page("cms-dates-published")
        draft = self._make_page("cms-dates-draft", publish=False)

        tree = {n.id: n for n in self.repo.get_cms_tree()}

        assert tree[published.id].last_edited_dt is not None
        assert tree[published.id].published_dt is not None
        assert tree[draft.id].last_edited_dt is not None
        assert tree[draft.id].published_dt is None

    def test_list_revisions_newest_first_and_flags_published(self):
        page = self._make_page("cms-history")
        ak_page_controller.save_revision(
            self.session,
            page.id,
            schemas.AkRevisionSaveIn(title="Tweede", body="# T", base_revision_number=1),
            edited_by="redacteur",
        )

        history = self.repo.list_revisions(page.id)

        assert [r.revision_number for r in history] == [2, 1]
        assert history[0].is_published is False
        assert history[1].is_published is True
        assert history[1].edited_by == "import_algoritmekader"

    def test_get_page_for_editing_returns_draft_not_published(self):
        page = self._make_page("cms-open-for-edit")
        ak_page_controller.save_revision(
            self.session,
            page.id,
            schemas.AkRevisionSaveIn(title="Concept", body="# C", base_revision_number=1),
            edited_by="redacteur",
        )

        result = self.repo.get_page_for_editing(page.id)

        assert result is not None
        assert result.latest_revision is not None
        assert result.latest_revision.title == "Concept"
        assert result.published_revision_number == 1

    def test_unknown_page_raises_404(self):
        with pytest.raises(HTTPException) as exc:
            ak_page_controller.get_page_for_editing(self.session, 999_999)
        assert exc.value.status_code == 404


@pytest.mark.integration
class TestAkCmsEndpoints:
    @classmethod
    def setup_class(cls) -> None:
        cls.client = TestClient(app)
        cls.session = next(get_db())
        cls.repo = AkPageRepository(cls.session)

        cls.page, _ = cls.repo.upsert_page(
            schemas.AkPageIn(slug="cms-http", page_type=AkPageType.PAGE)
        )
        revision, _ = cls.repo.upsert_revision_if_changed(
            cls.page.id,
            schemas.AkPageRevisionUpdatable(title="HTTP-pagina", body="# HTTP"),
            edited_by="import_algoritmekader",
        )
        cls.repo.publish_page(cls.page.id, revision.id)
        cls.session.commit()

    @classmethod
    def teardown_class(cls) -> None:
        delete_ak_test_pages(cls.session)
        cls.session.commit()
        cls.session.close()

    def test_get_pages_returns_the_tree(self):
        response = self.client.get("/aanleverapi/cms/ak/pages")

        assert response.status_code == 200
        paths = [node["path"] for node in response.json()]
        assert "/cms-http" in paths

    def test_get_page_returns_metadata_and_latest_revision(self):
        response = self.client.get(f"/aanleverapi/cms/ak/pages/{self.page.id}")

        assert response.status_code == 200
        body = response.json()
        assert body["path"] == "/cms-http"
        assert body["latest_revision"]["title"] == "HTTP-pagina"
        assert body["published_revision_number"] == 1

    def _preview_token(self, page_id: int, body: str, title: str = "Voorbeeldtitel") -> str:
        response = self.client.post(
            f"/aanleverapi/cms/ak/pages/{page_id}/preview-link",
            json={"title": title, "body": body},
        )
        assert response.status_code == 200
        return response.json()["url"].split("?voorbeeld=")[1]

    def test_preview_link_shows_unsaved_text_on_the_public_route(self):
        before = len(self.repo.list_revisions(self.page.id))
        token = self._preview_token(self.page.id, "# Nog niet opgeslagen\n\n!!! tip\n    Een tip.")

        response = self.client.get(f"/api/algoritmekader/page/cms-http?voorbeeld={token}")

        assert response.status_code == 200
        body = response.json()
        assert body["is_preview"] is True
        assert body["title"] == "Voorbeeldtitel"
        assert "Nog niet opgeslagen" in body["body_html"]
        assert 'class="admonition tip"' in body["body_html"]
        assert response.headers["cache-control"] == "no-store"
        assert "noindex" in response.headers["x-robots-tag"]
        assert len(self.repo.list_revisions(self.page.id)) == before

    def test_preview_link_url_points_at_the_public_page(self):
        response = self.client.post(
            f"/aanleverapi/cms/ak/pages/{self.page.id}/preview-link",
            json={"title": "T", "body": "x"},
        )

        assert "/nl/algoritmekader/cms-http?voorbeeld=" in response.json()["url"]

    def test_without_token_visitors_still_get_the_published_text(self):
        self._preview_token(self.page.id, "# Geheim concept")

        body = self.client.get("/api/algoritmekader/page/cms-http").json()

        assert body["is_preview"] is False
        assert "Geheim concept" not in (body["body_html"] or "")

    def test_preview_works_for_a_page_that_was_never_published(self):
        page, _ = self.repo.upsert_page(
            schemas.AkPageIn(slug="cms-http-unpublished", page_type=AkPageType.PAGE)
        )
        self.session.commit()
        assert self.client.get("/api/algoritmekader/page/cms-http-unpublished").status_code == 404

        token = self._preview_token(page.id, "# Eerste versie")
        response = self.client.get(
            f"/api/algoritmekader/page/cms-http-unpublished?voorbeeld={token}"
        )

        assert response.status_code == 200
        assert "Eerste versie" in response.json()["body_html"]

    def test_unknown_token_is_404_not_the_live_page(self):
        response = self.client.get("/api/algoritmekader/page/cms-http?voorbeeld=verzonnen")

        assert response.status_code == 404

    def test_token_is_bound_to_its_own_page(self):
        other, _ = self.repo.upsert_page(
            schemas.AkPageIn(slug="cms-http-other", page_type=AkPageType.PAGE)
        )
        self.session.commit()
        token = self._preview_token(other.id, "# Andere pagina")

        response = self.client.get(f"/api/algoritmekader/page/cms-http?voorbeeld={token}")

        assert response.status_code == 404

    def test_expired_token_is_404(self):
        token = self._preview_token(self.page.id, "# Verlopen")
        preview = require(self.session.get(models.AkPagePreview, token))
        preview.expires_dt = datetime.datetime.now(datetime.UTC) - datetime.timedelta(seconds=1)
        self.session.commit()

        response = self.client.get(f"/api/algoritmekader/page/cms-http?voorbeeld={token}")

        assert response.status_code == 404

    def test_cleanup_removes_expired_previews_and_keeps_valid_ones(self):
        expired = self._preview_token(self.page.id, "# Oud")
        valid = self._preview_token(self.page.id, "# Nieuw")
        require(self.session.get(models.AkPagePreview, expired)).expires_dt = datetime.datetime.now(
            datetime.UTC
        ) - datetime.timedelta(seconds=1)
        self.session.commit()

        removed = self.repo.delete_expired_previews(datetime.datetime.now(datetime.UTC))
        self.session.commit()

        assert removed >= 1
        self.session.expire_all()
        assert self.session.get(models.AkPagePreview, expired) is None
        assert self.session.get(models.AkPagePreview, valid) is not None

    def test_preview_link_for_unknown_page_is_404(self):
        response = self.client.post(
            "/aanleverapi/cms/ak/pages/999999/preview-link", json={"title": "", "body": ""}
        )

        assert response.status_code == 404

    def test_save_accepts_a_draft(self):
        base = self.repo.get_latest_revision_number(self.page.id)

        response = self.client.post(
            f"/aanleverapi/cms/ak/pages/{self.page.id}/revisions",
            json={
                "title": "Via HTTP bewerkt",
                "summary": None,
                "toelichting": None,
                "body": "# Via HTTP bewerkt",
                "edit_comment": "http-test",
                "base_revision_number": base,
            },
        )

        assert response.status_code == 200
        assert response.json()["revision_number"] == base + 1

    def test_a_saved_draft_is_actually_committed(self):
        base = self.repo.get_latest_revision_number(self.page.id)

        save = self.client.post(
            f"/aanleverapi/cms/ak/pages/{self.page.id}/revisions",
            json={
                "title": "Blijft na commit bestaan",
                "summary": None,
                "toelichting": None,
                "body": "# Blijft na commit bestaan",
                "edit_comment": None,
                "base_revision_number": base,
            },
        )
        assert save.status_code == 200

        # A separate request only sees committed data.
        readback = self.client.get(f"/aanleverapi/cms/ak/pages/{self.page.id}")
        assert readback.status_code == 200
        latest = readback.json()["latest_revision"]
        assert latest["revision_number"] == base + 1
        assert latest["body"] == "# Blijft na commit bestaan"

    def test_publish_over_http_makes_the_new_text_live(self):
        base = self.repo.get_latest_revision_number(self.page.id)

        save = self.client.post(
            f"/aanleverapi/cms/ak/pages/{self.page.id}/revisions",
            json={
                "title": "Gepubliceerde tekst",
                "summary": None,
                "toelichting": None,
                "body": "# Gepubliceerde tekst",
                "edit_comment": None,
                "base_revision_number": base,
            },
        )
        assert save.status_code == 200
        new_revision_id = save.json()["id"]

        publish = self.client.post(
            f"/aanleverapi/cms/ak/pages/{self.page.id}/publish",
            json={"revision_id": new_revision_id},
        )
        assert publish.status_code == 200

        readback = self.client.get(f"/aanleverapi/cms/ak/pages/{self.page.id}")
        body = readback.json()
        assert body["published_revision_id"] == new_revision_id
        assert body["latest_revision"]["body"] == "# Gepubliceerde tekst"

        public = self.client.get("/api/algoritmekader/page/cms-http")
        assert public.status_code == 200
        assert public.json()["body"] == "# Gepubliceerde tekst"

    @pytest.mark.critical
    def test_pentest_script_does_not_reach_the_preview_link(self):
        token = self._preview_token(
            self.page.id, "pentest\n\n<script>alert(document.domain)</script>", title="Test"
        )

        response = self.client.get(f"/api/algoritmekader/page/cms-http?voorbeeld={token}")

        assert response.status_code == 200
        html = response.json()["body_html"]
        assert "pentest" in html
        assert "<script" not in html
        assert "alert(" not in html

    @pytest.mark.critical
    def test_pentest_script_does_not_reach_the_published_page(self):
        base = self.repo.get_latest_revision_number(self.page.id)
        save = self.client.post(
            f"/aanleverapi/cms/ak/pages/{self.page.id}/revisions",
            json={
                "title": "Test",
                "summary": None,
                "toelichting": None,
                "body": 'pentest\n\n<script>alert(document.domain)</script>\n\n<img src=x onerror="alert(1)">',
                "edit_comment": None,
                "base_revision_number": base,
            },
        )
        assert save.status_code == 200
        publish = self.client.post(
            f"/aanleverapi/cms/ak/pages/{self.page.id}/publish",
            json={"revision_id": save.json()["id"]},
        )
        assert publish.status_code == 200

        html = self.client.get("/api/algoritmekader/page/cms-http").json()["body_html"]

        assert "pentest" in html
        assert "<script" not in html
        assert "onerror" not in html

    def test_body_html_is_rejected_from_a_client(self):
        response = self.client.post(
            f"/aanleverapi/cms/ak/pages/{self.page.id}/revisions",
            json={
                "title": "Injectie",
                "body": "# Injectie",
                "base_revision_number": 99,
                "body_html": "<script>alert(1)</script>",
            },
        )

        assert response.status_code == 422

    def test_edit_comment_longer_than_the_column_is_rejected(self):
        response = self.client.post(
            f"/aanleverapi/cms/ak/pages/{self.page.id}/revisions",
            json={
                "title": "Lange toelichting",
                "body": "# Lange toelichting",
                "edit_comment": "x" * 1025,
                "base_revision_number": 99,
            },
        )

        assert response.status_code == 422

    def test_unknown_page_returns_404_over_http(self):
        assert self.client.get("/aanleverapi/cms/ak/pages/999999").status_code == 404


@pytest.mark.integration
class TestImporterRespectsCmsOwnership:
    @classmethod
    def setup_class(cls) -> None:
        cls.session = next(get_db())
        cls.repo = AkPageRepository(cls.session)

    @classmethod
    def teardown_class(cls) -> None:
        delete_ak_test_pages(cls.session)
        cls.session.commit()
        cls.session.close()

    def test_get_by_parent_and_slug_resolves_like_upsert_page(self):
        page, _ = self.repo.upsert_page(
            schemas.AkPageIn(slug="resolve-root", page_type=AkPageType.PAGE)
        )
        child, _ = self.repo.upsert_page(
            schemas.AkPageIn(slug="resolve-child", page_type=AkPageType.PAGE, parent_id=page.id)
        )
        self.session.commit()

        assert require(self.repo.get_by_parent_and_slug(None, "resolve-root")).id == page.id
        assert require(self.repo.get_by_parent_and_slug(page.id, "resolve-child")).id == child.id
        assert self.repo.get_by_parent_and_slug(None, "no-such-slug") is None

    def test_cms_owned_pages_are_excluded_from_prune(self):
        owned, _ = self.repo.upsert_page(
            schemas.AkPageIn(slug="prune-owned", page_type=AkPageType.PAGE)
        )
        orphan, _ = self.repo.upsert_page(
            schemas.AkPageIn(slug="prune-orphan", page_type=AkPageType.PAGE)
        )
        for page in (owned, orphan):
            self.repo.add_redirect(f"/old{page.path}", page.id, AkPageRedirectReason.MIGRATION)
        self.repo.mark_cms_owned(owned.id)
        self.session.commit()

        migrated = self.repo.get_migrated_page_ids()
        assert {owned.id, orphan.id} <= migrated

        # Neither page was produced by this "run" -- both look stale.
        stale = migrated - set() - self.repo.get_cms_owned_page_ids()

        assert orphan.id in stale
        assert owned.id not in stale


@pytest.mark.integration
class TestAkTreeManagement:
    @classmethod
    def setup_class(cls) -> None:
        cls.session = next(get_db())
        cls.repo = AkPageRepository(cls.session)

    @classmethod
    def teardown_class(cls) -> None:
        delete_ak_test_pages(cls.session)
        cls.session.commit()
        cls.session.close()

    def _section(self, slug: str) -> schemas.AkPageDB:
        page, _ = self.repo.upsert_page(schemas.AkPageIn(slug=slug, page_type=AkPageType.SECTION))
        self.session.commit()
        return page

    def test_create_page_derives_slug_type_and_position(self):
        parent = self._section("cms-tree-parent")

        first = ak_page_controller.create_page(
            self.session,
            schemas.AkPageCreateIn(parent_id=parent.id, title="Wat is een Algoritme?"),
            edited_by="redacteur",
        )
        second = ak_page_controller.create_page(
            self.session,
            schemas.AkPageCreateIn(parent_id=parent.id, title="Tweede pagina"),
            edited_by="redacteur",
        )
        self.session.commit()

        assert first.slug == "wat-is-een-algoritme"
        assert first.path == f"{parent.path}/wat-is-een-algoritme"
        assert first.depth == parent.depth + 1
        assert first.page_type == AkPageType.PAGE
        assert second.position == first.position + 1
        assert first.cms_owned is True

    def test_new_page_is_not_visible_to_visitors(self):
        parent = self._section("cms-tree-invisible")
        created = ak_page_controller.create_page(
            self.session,
            schemas.AkPageCreateIn(parent_id=parent.id, title="Nog niet klaar"),
            edited_by="redacteur",
        )
        self.session.commit()

        assert created.published_revision_id is None
        assert self.repo.get_page_with_content(created.path) is None

    def test_duplicate_slug_under_same_parent_is_refused(self):
        parent = self._section("cms-tree-dup")
        ak_page_controller.create_page(
            self.session,
            schemas.AkPageCreateIn(parent_id=parent.id, title="Zelfde titel"),
        )
        self.session.commit()

        with pytest.raises(HTTPException) as exc:
            ak_page_controller.create_page(
                self.session,
                schemas.AkPageCreateIn(parent_id=parent.id, title="Zelfde titel"),
            )

        assert exc.value.status_code == 409
        assert "AK_SLUG_TAKEN" in exc.value.detail

    def test_reorder_renumbers_densely(self):
        parent = self._section("cms-tree-order")
        pages = [
            ak_page_controller.create_page(
                self.session,
                schemas.AkPageCreateIn(parent_id=parent.id, title=f"Pagina {i}"),
            )
            for i in range(3)
        ]
        self.session.commit()

        reversed_ids = [p.id for p in reversed(pages)]
        ak_page_controller.reorder_pages(
            self.session,
            schemas.AkPageReorderIn(parent_id=parent.id, ordered_ids=reversed_ids),
        )
        self.session.commit()

        children = self.repo.get_children(parent.id)
        assert [c.id for c in children] == reversed_ids
        assert [c.position for c in children] == [0, 1, 2]

    def test_move_rewrites_the_whole_subtree_and_writes_a_redirect_each(self):
        old_parent = self._section("cms-tree-from")
        new_parent = self._section("cms-tree-to")

        branch = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=old_parent.id, title="Tak")
        )
        child = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=branch.id, title="Kind")
        )
        grandchild = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=child.id, title="Kleinkind")
        )
        self.session.commit()

        old_paths = [branch.path, child.path, grandchild.path]

        result = ak_page_controller.move_page(
            self.session, branch.id, schemas.AkPageMoveIn(parent_id=new_parent.id)
        )
        self.session.commit()

        moved_grandchild = require(self.repo.get_page_for_editing(grandchild.id))
        assert moved_grandchild.path.startswith(f"{new_parent.path}/tak/kind/")
        assert moved_grandchild.depth == new_parent.depth + 3

        assert result.redirects_written == 3
        for old_path in old_paths:
            assert self.repo.get_redirect_by_old_path(old_path) is not None

    def test_moving_a_page_under_its_own_descendant_is_refused(self):
        root = self._section("cms-tree-cycle")
        child = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=root.id, title="Kind")
        )
        grandchild = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=child.id, title="Kleinkind")
        )
        self.session.commit()

        with pytest.raises(HTTPException) as exc:
            ak_page_controller.move_page(
                self.session, child.id, schemas.AkPageMoveIn(parent_id=grandchild.id)
            )

        assert exc.value.status_code == 409
        assert "AK_MOVE_CYCLE" in exc.value.detail

    def test_a_page_cannot_become_its_own_parent(self):
        page = self._section("cms-tree-self")

        with pytest.raises(HTTPException) as exc:
            ak_page_controller.move_page(
                self.session, page.id, schemas.AkPageMoveIn(parent_id=page.id)
            )

        assert exc.value.status_code == 409

    def test_rename_changes_the_path_and_leaves_a_redirect(self):
        parent = self._section("cms-tree-rename")
        page = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=parent.id, title="Oude naam")
        )
        child = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=page.id, title="Kind")
        )
        self.session.commit()
        old_page_path, old_child_path = page.path, child.path

        result = ak_page_controller.rename_page(
            self.session, page.id, schemas.AkPageRenameIn(slug="nieuwe-naam")
        )
        self.session.commit()

        assert result.page.path == f"{parent.path}/nieuwe-naam"
        assert result.redirects_written == 2
        assert self.repo.get_redirect_by_old_path(old_page_path) is not None
        assert self.repo.get_redirect_by_old_path(old_child_path) is not None

    def test_redirect_lookup_resolves_an_old_path(self):
        parent = self._section("cms-tree-redirect")
        page = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=parent.id, title="Verhuisd")
        )
        revision = require(require(self.repo.get_page_for_editing(page.id)).latest_revision)
        ak_page_controller.publish_revision(
            self.session, page.id, schemas.AkPublishIn(revision_id=revision.id), BackgroundTasks()
        )
        self.session.commit()
        old_path = page.path

        ak_page_controller.rename_page(
            self.session, page.id, schemas.AkPageRenameIn(slug="nieuwe-plek")
        )
        self.session.commit()

        assert self.repo.get_page_with_content(old_path) is None
        via_redirect = self.repo.get_page_by_redirect(old_path)
        assert via_redirect is not None
        assert via_redirect.path == f"{parent.path}/nieuwe-plek"

    def test_a_live_page_wins_over_a_stale_redirect(self):
        parent = self._section("cms-tree-reuse")
        first = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=parent.id, title="Eerste")
        )
        self.session.commit()
        contested_path = first.path

        ak_page_controller.rename_page(
            self.session, first.id, schemas.AkPageRenameIn(slug="verplaatst")
        )
        self.session.commit()
        assert self.repo.get_redirect_by_old_path(contested_path) is not None

        second = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=parent.id, title="Eerste")
        )
        revision = require(require(self.repo.get_page_for_editing(second.id)).latest_revision)
        ak_page_controller.publish_revision(
            self.session, second.id, schemas.AkPublishIn(revision_id=revision.id), BackgroundTasks()
        )
        self.session.commit()

        assert second.path == contested_path
        live = self.repo.get_page_with_content(contested_path)
        assert live is not None
        assert live.id == second.id

    def test_delete_preview_counts_descendants(self):
        parent = self._section("cms-tree-delcount")
        branch = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=parent.id, title="Tak")
        )
        for i in range(2):
            ak_page_controller.create_page(
                self.session, schemas.AkPageCreateIn(parent_id=branch.id, title=f"Kind {i}")
            )
        self.session.commit()

        preview = ak_page_controller.get_delete_preview(self.session, branch.id)

        assert preview.descendant_count == 2

    def test_delete_removes_the_subtree_and_closes_position_gaps(self):
        parent = self._section("cms-tree-delete")
        pages = [
            ak_page_controller.create_page(
                self.session, schemas.AkPageCreateIn(parent_id=parent.id, title=f"P{i}")
            )
            for i in range(3)
        ]
        child = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=pages[0].id, title="Kind")
        )
        self.session.commit()

        ak_page_controller.delete_page(self.session, pages[0].id)
        self.session.commit()

        assert self.repo.get_page_for_editing(pages[0].id) is None
        assert self.repo.get_page_for_editing(child.id) is None
        remaining = self.repo.get_children(parent.id)
        assert [p.position for p in remaining] == [0, 1]

    def test_new_cms_page_is_never_pruned_by_the_importer(self):
        parent = self._section("cms-tree-prunesafe")
        created = ak_page_controller.create_page(
            self.session, schemas.AkPageCreateIn(parent_id=parent.id, title="Alleen in het CMS")
        )
        self.session.commit()

        assert created.id not in self.repo.get_migrated_page_ids()
        assert created.id in self.repo.get_cms_owned_page_ids()

    def test_depth_warning_only_past_the_sidebar_limit(self):
        assert ak_page_controller.depth_warning(3) is None
        assert ak_page_controller.depth_warning(4) is not None


@pytest.mark.integration
class TestAkUrnCodes:
    @classmethod
    def setup_class(cls) -> None:
        cls.client = TestClient(app)
        cls.session = next(get_db())
        cls.repo = AkPageRepository(cls.session)

        for slug, page_type, urn, publish in (
            ("cms-urn-live", AkPageType.VEREISTE, "urn:nl:ak:ver:aia-96", True),
            ("cms-urn-concept", AkPageType.VEREISTE, "urn:nl:ak:ver:aia-97", False),
            ("cms-urn-other-type", AkPageType.HULPMIDDEL, "urn:nl:ak:ver:aia-98", False),
        ):
            page, _ = cls.repo.upsert_page(
                schemas.AkPageIn(slug=slug, page_type=page_type, urn=urn)
            )
            revision, _ = cls.repo.upsert_revision_if_changed(
                page.id,
                schemas.AkPageRevisionUpdatable(title=slug, body=f"# {slug}"),
                edited_by="import_algoritmekader",
            )
            if publish:
                cls.repo.publish_page(page.id, revision.id)
        cls.session.commit()

    @classmethod
    def teardown_class(cls) -> None:
        delete_ak_test_pages(cls.session)
        cls.session.commit()
        cls.session.close()

    def _codes(self, monkeypatch, page_type: AkPageType, urns: list[str]):
        monkeypatch.setattr(AkPageRepository, "get_urns", lambda _self, _type: urns)
        codes = ak_page_controller.get_urn_codes(self.session, page_type)
        return {code.code: code for code in codes}

    def test_next_urn_is_one_past_the_highest_number(self, monkeypatch):
        codes = self._codes(
            monkeypatch,
            AkPageType.VEREISTE,
            ["urn:nl:ak:ver:avg-01", "urn:nl:ak:ver:avg-13", "urn:nl:ak:ver:avg-07"],
        )

        assert codes["avg"].next_urn == "urn:nl:ak:ver:avg-14"
        assert codes["avg"].count == 3
        assert codes["avg"].label == "Algemene Verordening Gegevensbescherming"

    def test_a_code_starting_at_00_continues_at_01(self, monkeypatch):
        codes = self._codes(monkeypatch, AkPageType.MAATREGEL, ["urn:nl:ak:mtr:org-00"])

        assert codes["org"].next_urn == "urn:nl:ak:mtr:org-01"

    def test_an_unused_code_starts_at_01(self, monkeypatch):
        codes = self._codes(monkeypatch, AkPageType.VEREISTE, [])

        assert codes["arc"].next_urn == "urn:nl:ak:ver:arc-01"
        assert codes["arc"].count == 0

    def test_unknown_prefixes_and_odd_numbers_do_not_break_the_count(self, monkeypatch):
        codes = self._codes(
            monkeypatch,
            AkPageType.VEREISTE,
            ["urn:nl:ak:ver:avq-14", "urn:nl:ak:ver:woo-x", "urn:nl:ak:ver:woo-02"],
        )

        assert "avq" not in codes
        assert codes["woo"].count == 2
        assert codes["woo"].next_urn == "urn:nl:ak:ver:woo-03"

    def test_maatregelen_get_the_lifecycle_codes(self, monkeypatch):
        codes = self._codes(monkeypatch, AkPageType.MAATREGEL, [])

        assert list(codes) == ["org", "pba", "owp", "dat", "owk", "ver", "imp", "mon", "uit"]
        assert codes["owp"].label == "Ontwerp"

    def test_unpublished_pages_and_other_types_count_too(self):
        urns = self.repo.get_urns("ver")

        assert {
            "urn:nl:ak:ver:aia-96",
            "urn:nl:ak:ver:aia-97",
            "urn:nl:ak:ver:aia-98",
        } <= set(urns)
        assert all(urn.startswith("urn:nl:ak:ver:") for urn in urns)

    def test_cms_tree_carries_the_urn(self):
        urns = {node.slug: node.urn for node in self.repo.get_cms_tree()}

        assert urns["cms-urn-live"] == "urn:nl:ak:ver:aia-96"
        assert urns["cms-urn-concept"] == "urn:nl:ak:ver:aia-97"

    def test_endpoint_returns_the_codes_for_a_vereiste(self):
        response = self.client.get(
            "/aanleverapi/cms/ak/urn-codes", params={"page_type": "VEREISTE"}
        )

        assert response.status_code == 200
        aia = next(code for code in response.json() if code["code"] == "aia")
        assert aia["next_urn"] == "urn:nl:ak:ver:aia-99"

    def test_endpoint_refuses_a_page_type_without_codes(self):
        response = self.client.get(
            "/aanleverapi/cms/ak/urn-codes", params={"page_type": "HULPMIDDEL"}
        )

        assert response.status_code == 422
