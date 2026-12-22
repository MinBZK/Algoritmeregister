from dataclasses import replace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app import schemas
from app.crud.ak_page import AkPageRepository
from app.main import app
from app.routers.public import ak_page as ak_page_router
from app.services import ak_search
from app.services.ak_search import (
    AkSearchHit,
    SnippetPart,
    excerpt,
    heading_ids,
    plain_snippet,
    readable_words,
    result_url,
    section_and_text,
    split_headline,
)
from app.services.rag.fusion import ChunkHit

_BASE = ChunkHit(
    source_type="ak_page",
    source_id="1",
    title="IAMA",
    path="/nl/algoritmekader/hulpmiddelen/IAMA",
    page_type="HULPMIDDEL",
    field="body",
    chunk_index=0,
    content="",
)


def chunk(content: str, field: str = "body", **overrides) -> ChunkHit:
    return replace(_BASE, content=content, field=field, **overrides)


@pytest.fixture
def anyio_backend():
    return "asyncio"


class TestSectionAndText:
    @pytest.mark.critical
    def test_a_body_chunk_under_a_heading_trail_takes_the_deepest_heading(self):
        hit = chunk(
            "IAMA\n## Toepassing > Relevantie\nHet IAMA staat nationaal in de belangstelling."
        )

        assert section_and_text(hit) == (
            "Relevantie",
            "Het IAMA staat nationaal in de belangstelling.",
        )

    @pytest.mark.critical
    def test_a_body_chunk_that_opens_with_its_own_heading_takes_that_heading(self):
        hit = chunk(
            "IAMA\n### Relatie tot IAMA\nGebruikers geven verschillen aan.\n## Volgende\nMeer."
        )

        assert section_and_text(hit) == (
            "Relatie tot IAMA",
            "Gebruikers geven verschillen aan. Volgende Meer.",
        )

    @pytest.mark.critical
    def test_a_summary_chunk_shows_the_summary_without_title_type_and_tags(self):
        hit = chunk(
            "IAMA\nHULPMIDDEL\nVan toepassing op: Jurist\nBronnen: ADR\nHet IAMA helpt.",
            field="summary",
        )

        assert section_and_text(hit) == (None, "Het IAMA helpt.")

    @pytest.mark.critical
    def test_a_summary_of_only_tags_keeps_the_tags(self):
        hit = chunk("IAMA\nHULPMIDDEL\nVan toepassing op: Jurist", field="summary")

        assert section_and_text(hit) == (None, "Van toepassing op: Jurist")

    @pytest.mark.critical
    def test_markdown_emphasis_is_stripped_from_the_text(self):
        hit = chunk("FAQ\n## Rollen\n- **Jurist** - Privacy-__juristen__ en `code`")

        assert section_and_text(hit) == ("Rollen", "- Jurist - Privacy-juristen en code")

    @pytest.mark.critical
    def test_a_glossary_chunk_shows_the_definition(self):
        hit = chunk(
            "bias: Een systematische afwijking.",
            field="definition",
            source_type="ak_glossary",
            page_type=None,
        )

        assert section_and_text(hit) == (None, "Een systematische afwijking.")


class TestSnippets:
    @pytest.mark.critical
    def test_the_headline_markers_become_match_parts(self):
        assert split_headline("Het IAMA en de DPIA.") == [
            SnippetPart("Het ", False),
            SnippetPart("IAMA", True),
            SnippetPart(" en de ", False),
            SnippetPart("DPIA", True),
            SnippetPart(".", False),
        ]

    @pytest.mark.critical
    def test_an_excerpt_from_the_middle_is_marked_as_cut_on_both_sides(self):
        body = "Begin van de tekst. Het IAMA heeft overlap met de DPIA. Einde van de tekst."

        parts = excerpt("Het IAMA heeft overlap met de DPIA.", body)

        assert parts[0] == SnippetPart("… ", False)
        assert parts[-1] == SnippetPart(" …", False)
        assert SnippetPart("IAMA", True) in parts

    @pytest.mark.critical
    def test_an_excerpt_that_is_the_whole_text_gets_no_ellipsis(self):
        body = "Het IAMA heeft overlap."

        assert excerpt("Het IAMA heeft overlap.", body) == [
            SnippetPart("Het ", False),
            SnippetPart("IAMA", True),
            SnippetPart(" heeft overlap.", False),
        ]

    @pytest.mark.critical
    def test_a_long_plain_snippet_is_cut_at_a_word(self):
        [part] = plain_snippet("woord " * 100)

        assert part.text.endswith("woord …")
        assert len(part.text) <= 302
        assert not part.match


class TestLinks:
    @pytest.mark.critical
    def test_a_result_links_to_its_section_with_the_search_terms(self):
        assert result_url("/nl/algoritmekader/hulpmiddelen/IAMA", "iama dpia", "relevantie") == (
            "/nl/algoritmekader/hulpmiddelen/IAMA?zoekterm=iama%20dpia#relevantie"
        )

    @pytest.mark.critical
    def test_a_glossary_result_keeps_its_own_anchor(self):
        assert result_url("/nl/algoritmekader/woordenlijst#bias-3", "bias", None) == (
            "/nl/algoritmekader/woordenlijst?zoekterm=bias#bias-3"
        )

    @pytest.mark.critical
    def test_without_search_terms_the_link_has_no_query(self):
        assert result_url("/nl/algoritmekader/rollen/jurist", "", None) == (
            "/nl/algoritmekader/rollen/jurist"
        )

    @pytest.mark.critical
    def test_heading_ids_are_found_by_their_text(self):
        html = (
            '<h2 id="relevantie">Relevantie</h2><p>tekst</p>'
            '<h3 id="relatie-tot-iama">Relatie  tot <em>IAMA</em></h3><h4>Zonder id</h4>'
        )

        assert heading_ids(html) == {
            "relevantie": "relevantie",
            "relatie tot iama": "relatie-tot-iama",
        }


class TestReadableWords:
    @pytest.mark.critical
    def test_a_corrected_stem_becomes_the_shortest_word_found_in_the_text(self):
        forms = [("algoritm", "algoritmes"), ("algoritm", "algoritme")]

        assert readable_words(["algoritm"], forms) == ["algoritme"]

    @pytest.mark.critical
    def test_each_stem_keeps_its_place_in_the_query(self):
        forms = [("bias", "bias"), ("risicoprofiler", "risicoprofilering")]

        assert readable_words(["risicoprofiler", "bias"], forms) == ["risicoprofilering", "bias"]

    @pytest.mark.critical
    def test_a_stem_without_a_word_in_the_text_is_kept(self):
        assert readable_words(["verantwoordelijkhd"], []) == ["verantwoordelijkhd"]


def _hit(url: str = "/nl/algoritmekader/hulpmiddelen/IAMA?zoekterm=iama#relevantie"):
    return AkSearchHit(
        title="IAMA",
        path="/nl/algoritmekader/hulpmiddelen/IAMA",
        url=url,
        page_type="HULPMIDDEL",
        source_type="ak_page",
        section="Relevantie",
        snippet=[SnippetPart("Het IAMA.", False)],
        extra_matches=2,
    )


def _fake_search_sync(captured):
    def fake(session, terms, vector, limit):
        captured.update(terms=terms, vector=vector, limit=limit)
        return [_hit()]

    return fake


class TestSearchAk:
    @pytest.mark.critical
    @pytest.mark.anyio
    async def test_without_a_gateway_credential_only_the_text_leg_runs(self, monkeypatch):
        captured = {}

        async def must_not_embed(query):
            raise AssertionError("no embedding without a credential")

        monkeypatch.setenv("BIGO_CLIENT_ID", "")
        monkeypatch.setattr(ak_search, "embed_query", must_not_embed)
        monkeypatch.setattr(ak_search, "_search_sync", _fake_search_sync(captured))

        results, semantic = await ak_search.search_ak(MagicMock(), "Wat is een IAMA?")

        assert semantic is False
        assert captured["vector"] is None
        assert captured["terms"] == "is een IAMA"
        assert results == [_hit()]

    @pytest.mark.critical
    @pytest.mark.anyio
    async def test_a_failing_gateway_falls_back_to_the_text_leg(self, monkeypatch):
        captured = {}

        async def failing_embed(query):
            raise RuntimeError("gateway down")

        monkeypatch.setenv("BIGO_CLIENT_ID", "test-client")
        monkeypatch.setattr(ak_search, "embed_query", failing_embed)
        monkeypatch.setattr(ak_search, "_search_sync", _fake_search_sync(captured))

        _, semantic = await ak_search.search_ak(MagicMock(), "iama")

        assert semantic is False
        assert captured["vector"] is None

    @pytest.mark.critical
    @pytest.mark.anyio
    async def test_with_a_gateway_the_query_vector_is_passed_on(self, monkeypatch):
        async def fake_embed(query):
            return [0.1] * 1536

        captured = {}
        monkeypatch.setenv("BIGO_CLIENT_ID", "test-client")
        monkeypatch.setattr(ak_search, "embed_query", fake_embed)
        monkeypatch.setattr(ak_search, "_search_sync", _fake_search_sync(captured))

        _, semantic = await ak_search.search_ak(MagicMock(), "iama")

        assert semantic is True
        assert captured["vector"] == [0.1] * 1536


@pytest.fixture
def client():
    return TestClient(app)


class TestSearchEndpoints:
    @pytest.mark.critical
    def test_search_returns_results_and_the_semantic_flag(self, client, monkeypatch):
        async def fake_search(db, q):
            hit = AkSearchHit(
                title="IAMA",
                path="/nl/algoritmekader/hulpmiddelen/IAMA",
                url="/nl/algoritmekader/hulpmiddelen/IAMA",
                page_type="HULPMIDDEL",
                source_type="ak_page",
                section="Relevantie",
                snippet=[SnippetPart("Het ", False), SnippetPart("IAMA", True)],
                extra_matches=1,
            )
            return [hit], True

        monkeypatch.setattr(ak_page_router, "search_ak", fake_search)

        response = client.get("/api/algoritmekader/search", params={"q": "iama"})

        assert response.status_code == 200
        body = response.json()
        assert body["semantic"] is True
        assert body["results"][0]["section"] == "Relevantie"
        assert body["results"][0]["snippet"][1] == {"text": "IAMA", "match": True}

    @pytest.mark.critical
    @pytest.mark.parametrize("q", ["a", "x" * 201])
    def test_search_rejects_a_too_short_or_too_long_query(self, client, q):
        response = client.get("/api/algoritmekader/search", params={"q": q})

        assert response.status_code == 422

    @pytest.mark.critical
    def test_suggestions_return_page_titles(self, client, monkeypatch):
        monkeypatch.setattr(
            AkPageRepository,
            "search_titles",
            lambda self, q: [schemas.AkSearchSuggestion(title="IAMA", path="/hulpmiddelen/IAMA")],
        )

        response = client.get("/api/algoritmekader/search/suggestions", params={"q": "iam"})

        assert response.status_code == 200
        assert response.json() == [{"title": "IAMA", "path": "/hulpmiddelen/IAMA"}]


_IAMA_BODY = "Het IAMA helpt discriminatie in een algoritme vroeg te herkennen."


def _add_ak_page(session, slug: str, published: bool) -> None:
    from app.domain.ak_content import AkPageType
    from app.models import AkPage, AkPageRevision, RagChunk

    page = AkPage(
        page_type=AkPageType.HULPMIDDEL,
        slug=slug,
        path=f"/hulpmiddelen/{slug}",
    )
    session.add(page)
    session.flush()
    revision = AkPageRevision(
        page_id=page.id,
        revision_number=1,
        title="IAMA",
        body_html='<h2 id="relevantie">Relevantie</h2>',
    )
    session.add(revision)
    session.flush()
    if published:
        page.published_revision_id = revision.id
    session.add(
        RagChunk(
            source_type="ak_page",
            source_id=str(page.id),
            revision_id=revision.id,
            title="IAMA",
            path=f"/nl/algoritmekader/hulpmiddelen/{slug}",
            page_type="HULPMIDDEL",
            field="body",
            chunk_index=0,
            content=f"IAMA\n## Relevantie\n{_IAMA_BODY}",
            embedding=[0.0] * 1536,
        )
    )
    session.flush()


@pytest.mark.integration
def test_the_search_queries_execute_against_the_real_schema(rollback_db):
    from sqlalchemy import delete

    from app.crud.ak_search import AK_SOURCE_TYPES
    from app.models import RagChunk

    rollback_db.execute(delete(RagChunk).where(RagChunk.source_type.in_(AK_SOURCE_TYPES)))
    _add_ak_page(rollback_db, "test-iama-gepubliceerd", published=True)
    _add_ak_page(rollback_db, "test-iama-concept", published=False)

    hits = ak_search._search_sync(rollback_db, "iama", [0.0] * 1536, 10)
    typo_hits = ak_search._search_sync(rollback_db, "discrminatie", None, 10)
    suggestions = AkPageRepository(rollback_db).search_titles("test-iama-gepubliceerd")
    escaped = AkPageRepository(rollback_db).search_titles("test%iama_")

    assert [hit.url for hit in hits] == [
        "/nl/algoritmekader/hulpmiddelen/test-iama-gepubliceerd?zoekterm=iama#relevantie"
    ]
    assert hits[0].section == "Relevantie"
    assert hits[0].extra_matches == 0
    assert [hit.url for hit in typo_hits] == [
        "/nl/algoritmekader/hulpmiddelen/test-iama-gepubliceerd?zoekterm=discriminatie#relevantie"
    ]
    assert suggestions == [
        schemas.AkSearchSuggestion(title="IAMA", path="/hulpmiddelen/test-iama-gepubliceerd")
    ]
    assert escaped == []


@pytest.mark.integration
def test_only_searched_words_go_into_the_marking_link():
    from app.crud.ak_search import AkSearchRepository
    from app.db.database import SessionLocal

    with SessionLocal() as session:
        words = AkSearchRepository(session).searched_words(["is", "een", "bias", "AI"])

    assert words == ["bias", "AI"]


@pytest.mark.integration
def test_a_corrected_typo_links_with_a_word_from_the_text_not_its_stem(rollback_db):
    from app.models import RagChunk

    rollback_db.add(
        RagChunk(
            source_type="ak_glossary",
            source_id="test-risicoprofilering",
            title="risicoprofilering",
            path="/nl/algoritmekader/woordenlijst#risicoprofilering",
            field="definition",
            chunk_index=0,
            content="risicoprofilering: Het indelen van personen naar een ingeschat risico.",
            embedding=[0.0] * 1536,
        )
    )
    rollback_db.flush()

    hits = ak_search._search_sync(rollback_db, "risicoprofileirng", None, 10)

    assert hits
    assert all("zoekterm=risicoprofilering" in hit.url for hit in hits)
