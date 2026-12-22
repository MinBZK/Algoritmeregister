"""Integration tests for the public AK read path (brok 3.1/3.2/3.7).

Covers `AkPageRepository.get_page_with_content()` and the `hide_path` field
on `get_navigation_tree()` -- both new in this brok. Uses a real DB session
(`@pytest.mark.integration`), same pattern as `test_smart_search.py`.
"""

import datetime

import pytest
from fastapi.testclient import TestClient

from app import schemas
from app.crud.ak_page import AkPageRepository, derive_meta_description
from app.crud.rag_chunk import GLOSSARY_PATH, glossary_anchor
from app.domain.ak_content import AkPageType
from app.main import app
from app.middleware.middleware import get_db
from app.routers.public.default import get_sitemap_urls
from tests.conftest import delete_ak_test_pages


class TestDeriveMetaDescription:
    """Pure-function tests for the brok 3.7 meta-description fallback --
    no DB needed.
    """

    def test_uses_summary_when_present(self):
        assert (
            derive_meta_description("A short summary.", "<p>Body text</p>", "Title")
            == "A short summary."
        )

    def test_falls_back_to_stripped_body_when_no_summary(self):
        result = derive_meta_description(None, "<p>Hello <b>world</b>.</p>", "Title")
        assert result == "Hello world."

    def test_truncates_long_body_with_ellipsis(self):
        long_text = "word " * 60  # well over 155 characters
        result = derive_meta_description(None, f"<p>{long_text}</p>", "Title")
        assert result.endswith("…")
        assert len(result) <= 156

    def test_falls_back_to_title_when_body_is_empty(self):
        assert derive_meta_description(None, "", "Some Page") == "Some Page — Algoritmekader"
        assert derive_meta_description(None, None, "Some Page") == "Some Page — Algoritmekader"

    def test_falls_back_to_title_when_body_is_only_markup(self):
        assert (
            derive_meta_description(None, "<div></div>", "Some Page")
            == "Some Page — Algoritmekader"
        )

    def test_empty_summary_string_falls_through_to_body(self):
        result = derive_meta_description("", "<p>Body text</p>", "Title")
        assert result == "Body text"


@pytest.mark.integration
class TestAkPagePublicRead:
    @classmethod
    def setup_class(cls) -> None:
        cls.session = next(get_db())
        cls.repo = AkPageRepository(cls.session)

        cls.published_page, _ = cls.repo.upsert_page(
            schemas.AkPageIn(
                slug="test-published",
                page_type=AkPageType.PAGE,
                hide_path=True,
            )
        )
        revision, _ = cls.repo.upsert_revision_if_changed(
            cls.published_page.id,
            schemas.AkPageRevisionUpdatable(title="Test Page", body="# Body"),
        )
        cls.repo.publish_page(cls.published_page.id, revision.id)

        cls.draft_page, _ = cls.repo.upsert_page(
            schemas.AkPageIn(slug="test-draft", page_type=AkPageType.PAGE)
        )
        cls.repo.upsert_revision_if_changed(
            cls.draft_page.id,
            schemas.AkPageRevisionUpdatable(title="Draft Page", body="# Draft"),
        )
        # Deliberately never published.

        cls.session.commit()

    @classmethod
    def teardown_class(cls) -> None:
        delete_ak_test_pages(cls.session)
        cls.session.commit()
        cls.session.close()

    def test_get_page_with_content_returns_published_page(self):
        result = self.repo.get_page_with_content("/test-published")
        assert result is not None
        assert result.title == "Test Page"
        assert result.body == "# Body"

    def test_get_page_with_content_none_for_unpublished(self):
        """A concept must never leak to a public reader."""
        assert self.repo.get_page_with_content("/test-draft") is None

    def test_get_page_with_content_none_for_unknown_path(self):
        assert self.repo.get_page_with_content("/does-not-exist") is None

    def test_navigation_tree_exposes_hide_path(self):
        tree = self.repo.get_navigation_tree()
        node = next(n for n in tree if n.path == "/test-published")
        assert node.hide_path is True

    def test_get_page_with_content_derives_meta_description(self):
        """No `summary`, and `body_html` is never set by this fixture (only
        the render pipeline sets it) -- falls all the way back to the title.
        """
        result = self.repo.get_page_with_content("/test-published")
        assert result is not None
        assert result.meta_description == "Test Page — Algoritmekader"

    def test_navigation_tree_derives_summary_from_body_when_missing(self):
        """`AkChildCards.vue` renders `summary` as a tile's blurb. A page with
        real content but no manually-entered summary should still get a blurb
        instead of a bare title -- see `_derive_tile_summary` in
        `crud/ak_page.py`. Reachable only through the render pipeline's own
        output (`sync_derived_fields`, what `publish_revision` actually calls),
        not through a hand-typed HTML string, so this matches production.
        """
        page, _ = self.repo.upsert_page(
            schemas.AkPageIn(slug="test-derived-summary", page_type=AkPageType.PAGE)
        )
        revision, _ = self.repo.upsert_revision_if_changed(
            page.id,
            schemas.AkPageRevisionUpdatable(
                title="Derived Summary Page", body="# Kop\n\nEen test-alinea."
            ),
        )
        self.repo.sync_derived_fields(
            revision.id,
            body_html="<h1>Kop</h1>\n<p>Een test-alinea.</p>",
            rendered_dt=datetime.datetime.now(datetime.UTC),
            summary=None,
        )
        self.repo.publish_page(page.id, revision.id)
        self.session.commit()

        tree = self.repo.get_navigation_tree()
        node = next(n for n in tree if n.path == page.path)
        assert node.summary == "Kop Een test-alinea."

    def test_navigation_tree_does_not_override_an_existing_summary(self):
        """A real editorial summary must win over the derived fallback --
        proven with `body_html` set to different text, so an override would be
        detectable rather than accidentally matching.
        """
        page, _ = self.repo.upsert_page(
            schemas.AkPageIn(slug="test-explicit-summary", page_type=AkPageType.PAGE)
        )
        revision, _ = self.repo.upsert_revision_if_changed(
            page.id,
            schemas.AkPageRevisionUpdatable(
                title="Explicit Summary Page",
                body="# Kop",
                summary="Handmatig ingevoerde samenvatting.",
            ),
        )
        self.repo.sync_derived_fields(
            revision.id,
            body_html="<h1>Tekst die niet gebruikt mag worden</h1>",
            rendered_dt=datetime.datetime.now(datetime.UTC),
            summary=None,
        )
        self.repo.publish_page(page.id, revision.id)
        self.session.commit()

        tree = self.repo.get_navigation_tree()
        node = next(n for n in tree if n.path == page.path)
        assert node.summary == "Handmatig ingevoerde samenvatting."


@pytest.mark.integration
class TestAkGlossaryPublicRead:
    """Covers GET /api/algoritmekader/glossary -- the same slug the RAG
    citation builds for this term (app/crud/rag_chunk.py) must land here.
    """

    @classmethod
    def setup_class(cls) -> None:
        cls.client = TestClient(app)
        cls.session = next(get_db())
        cls.repo = AkPageRepository(cls.session)
        cls.term = cls.repo.add_glossary_term("Test Zelflerend Algoritme", "Een testdefinitie.")
        cls.session.commit()

    @classmethod
    def teardown_class(cls) -> None:
        cls.repo.delete_glossary_term(cls.term.id)
        cls.session.commit()
        cls.session.close()

    def test_glossary_endpoint_returns_a_url_safe_slug(self):
        response = self.client.get("/api/algoritmekader/glossary")
        assert response.status_code == 200

        entry = next(t for t in response.json() if t["term"] == "Test Zelflerend Algoritme")
        assert entry["slug"] == f"test-zelflerend-algoritme-{self.term.id}"
        assert entry["definition"] == "Een testdefinitie."

    def test_the_slug_is_the_anchor_the_rag_citation_links_to(self):
        """The docstring above only holds if both sides agree -- assert it
        rather than trusting that they still call the same function.
        """
        response = self.client.get("/api/algoritmekader/glossary")
        entry = next(t for t in response.json() if t["term"] == "Test Zelflerend Algoritme")

        citation_path = f"{GLOSSARY_PATH}#{glossary_anchor(self.term.term, self.term.id)}"
        assert citation_path == f"{GLOSSARY_PATH}#{entry['slug']}"


@pytest.mark.integration
class TestAkSitemapEntries:
    """Covers `AkPageRepository.get_sitemap_entries()` (brok 3.7)."""

    @classmethod
    def setup_class(cls) -> None:
        cls.session = next(get_db())
        cls.repo = AkPageRepository(cls.session)

        cls.published_page, _ = cls.repo.upsert_page(
            schemas.AkPageIn(slug="sitemap-published", page_type=AkPageType.PAGE)
        )
        revision, _ = cls.repo.upsert_revision_if_changed(
            cls.published_page.id,
            schemas.AkPageRevisionUpdatable(title="Sitemap Page", body="# Body"),
        )
        cls.repo.publish_page(cls.published_page.id, revision.id)

        cls.draft_page, _ = cls.repo.upsert_page(
            schemas.AkPageIn(slug="sitemap-draft", page_type=AkPageType.PAGE)
        )
        cls.repo.upsert_revision_if_changed(
            cls.draft_page.id,
            schemas.AkPageRevisionUpdatable(title="Sitemap Draft", body="# Draft"),
        )
        # Deliberately never published.

        cls.external_page, _ = cls.repo.upsert_page(
            schemas.AkPageIn(
                slug="sitemap-external",
                page_type=AkPageType.PAGE,
                external_url="https://example.org",
            )
        )
        external_revision, _ = cls.repo.upsert_revision_if_changed(
            cls.external_page.id,
            schemas.AkPageRevisionUpdatable(title="Sitemap External", body="# External"),
        )
        # Published despite external_url set -- exercises the defensive
        # exclusion even though real link-out entries never have a revision.
        cls.repo.publish_page(cls.external_page.id, external_revision.id)

        cls.session.commit()

    @classmethod
    def teardown_class(cls) -> None:
        delete_ak_test_pages(cls.session)
        cls.session.commit()
        cls.session.close()

    def test_includes_published_page(self):
        paths = {entry.path for entry in self.repo.get_sitemap_entries()}
        assert "/sitemap-published" in paths

    def test_excludes_unpublished_page(self):
        paths = {entry.path for entry in self.repo.get_sitemap_entries()}
        assert "/sitemap-draft" not in paths

    def test_excludes_external_url_page(self):
        paths = {entry.path for entry in self.repo.get_sitemap_entries()}
        assert "/sitemap-external" not in paths

    def test_lastmod_is_revision_create_dt(self):
        entry = next(e for e in self.repo.get_sitemap_entries() if e.path == "/sitemap-published")
        assert entry.lastmod is not None

    def test_sitemap_urls_endpoint_lists_ak_page_once(self):
        locs = [entry["loc"] for entry in get_sitemap_urls(self.session)]
        assert locs.count("/nl/algoritmekader/sitemap-published") == 1
        assert "/nl/algoritmekader/sitemap-draft" not in locs
        assert "/nl/algoritmekader/sitemap-external" not in locs
