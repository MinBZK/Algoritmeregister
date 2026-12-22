from unittest.mock import MagicMock

import pytest

from app.services.rag import retrieval as retrieval_module
from app.services.rag.fusion import ChunkHit
from app.services.rag.retrieval import content_words, contextualise_query, debug_line


@pytest.mark.critical
def test_a_self_contained_question_is_embedded_unchanged():
    message = "Wanneer is mijn algoritme een hoog-risico AI-systeem volgens de AI-verordening?"
    assert contextualise_query(message, []) == message


@pytest.mark.critical
def test_a_short_follow_up_gets_the_previous_user_turn_prepended():
    history = [
        {"role": "user", "content": "Wat is een hoog-risico AI-systeem?"},
        {"role": "assistant", "content": "Dat is een systeem dat..."},
    ]
    assert contextualise_query("en welke vereisten gelden dan?", history) == (
        "Wat is een hoog-risico AI-systeem?\nen welke vereisten gelden dan?"
    )


@pytest.mark.critical
def test_a_follow_up_without_history_stays_unchanged():
    assert contextualise_query("en dan?", []) == "en dan?"


@pytest.mark.critical
def test_question_words_are_stripped_from_the_full_text_query():
    assert content_words("Op welke pagina staat de term gebruiksverantwoordelijke?") == (
        "Op de gebruiksverantwoordelijke"
    )


@pytest.mark.critical
def test_a_query_of_only_question_words_becomes_empty():
    assert content_words("welke pagina bevat") == ""


class FakeClient:
    async def embed(self, model, texts):
        return [[0.0] * 1536 for _ in texts]


def _fake_sessionmaker():
    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    return lambda: FakeSession()


@pytest.mark.critical
@pytest.mark.anyio
async def test_the_text_leg_searches_with_the_contextualised_query(monkeypatch):
    """On a follow-up, the full-text leg must see the referent too -- searching
    with the raw message alone (e.g. "en welke vereisten gelden dan?") finds
    nothing to search on.
    """
    captured = {}

    def fake_search_text(session, query, query_vector, limit, max_distance=None):
        captured["query"] = query
        captured["vector"] = query_vector
        return []

    monkeypatch.setattr(retrieval_module, "get_bigo_client", lambda: FakeClient())
    monkeypatch.setattr(retrieval_module, "SessionLocal", _fake_sessionmaker())
    monkeypatch.setattr(retrieval_module, "search_vector", lambda *a, **k: [])
    monkeypatch.setattr(retrieval_module, "search_text", fake_search_text)
    monkeypatch.setattr(retrieval_module, "search_taxonomy", lambda *a, **k: [])

    history = [
        {"role": "user", "content": "Wat is een hoog-risico AI-systeem?"},
        {"role": "assistant", "content": "Dat is een systeem dat..."},
    ]
    await retrieval_module.retrieve("en welke vereisten gelden dan?", history)

    assert captured["query"] == (
        "Wat is een hoog-risico AI-systeem?\nen welke vereisten gelden dan?"
    )
    # De tekstleg begrenst op dezelfde afstand als de vectorleg en heeft daar
    # de vector van de vraag voor nodig.
    assert captured["vector"]


@pytest.mark.integration
def test_both_legs_execute_against_the_real_schema():
    from app.db.database import SessionLocal
    from app.services.rag.fusion import ChunkHit
    from app.services.rag.retrieval import search_text, search_vector

    with SessionLocal() as session:
        vector_hits = search_vector(session, [0.0] * 1536, limit=5)
        text_hits = search_text(session, "gebruiksverantwoordelijke", [0.0] * 1536, limit=5)

    # Asserts that the SQL executes -- that it parses, that 'NLD'::regconfig
    # resolves and that the vector cast works -- not that it finds nothing.
    # The same query must hold whether the chunk index is empty or populated.
    assert isinstance(vector_hits, list)
    assert isinstance(text_hits, list)
    assert all(isinstance(hit, ChunkHit) for hit in vector_hits + text_hits)


@pytest.mark.integration
def test_own_chunks_execute_against_the_real_schema():
    from app.db.database import SessionLocal
    from app.services.rag.retrieval import own_chunks

    with SessionLocal() as session:
        hits = own_chunks(session, "publication", "no-such-lars", [0.0] * 1536)

    assert hits == []


@pytest.mark.integration
def test_taxonomy_leg_executes_against_the_real_schema():
    """search_taxonomy zelf werd tot nu toe alleen gemockt getest; dit bewijst
    dat de query -- de regex-woordgrensmatch, de HAVING op paginacount, de
    join naar de gepubliceerde revisie -- daadwerkelijk parseert en uitvoert."""
    from app.db.database import SessionLocal
    from app.services.rag.fusion import ChunkHit
    from app.services.rag.retrieval import search_taxonomy

    with SessionLocal() as session:
        hits = search_taxonomy(session, "Wat is een IAMA?")
        tagged = search_taxonomy(session, "Wat zegt het kader over duurzaamheid?")

    # backend:test draait tegen een lege service-database (zie de eval-job
    # verderop in .gitlab-ci.yml) -- of 'duurzaamheid' daar iets tagt hangt af
    # van of AK-content geimporteerd is, dus alleen vorm controleren, geen
    # aantal. evals/run_eval.py bevestigt dat tegen de echte, gevulde data.
    assert isinstance(hits, list)
    assert isinstance(tagged, list)
    assert all(isinstance(hit, ChunkHit) for hit in hits + tagged)


def _hit(
    title: str,
    field: str = "body",
    distance: float | None = None,
    page_id: int = 1,
) -> ChunkHit:
    return ChunkHit(
        source_type="ak_page",
        source_id=str(page_id),
        title=title,
        path="/p",
        page_type="maatregel",
        field=field,
        chunk_index=0,
        content="x",
        distance=distance,
    )


@pytest.mark.critical
def test_debug_line_shows_which_leg_found_each_chunk():
    """Beide legs begrenzen nu op afstand, dus een treffer uit de tekstleg heeft
    ook een afstand. Waar hij vandaan komt moet daarom uit de legs zelf komen."""
    both = _hit("Impact Assessment Mensenrechten", distance=0.19, page_id=1)
    text_only = _hit("Transparantie", field="summary", distance=0.31, page_id=2)
    vector_only = _hit("AIIA", distance=0.44, page_id=3)

    line = debug_line(
        "Wat is een IAMA?",
        "Wat is een IAMA?",
        [both, vector_only],
        [both, text_only],
        [both, text_only, vector_only],
    )

    assert "\n" not in line
    assert len(line) <= 120, line
    assert "v2[.19-.44]" in line and "t2" in line
    assert "*Impact Ass\u00b7b.19" in line
    assert "~Transparan\u00b7s.31" in line
    assert "AIIA\u00b7b.44" in line and "*AIIA" not in line and "~AIIA" not in line


@pytest.mark.critical
def test_debug_line_marks_a_contextualised_query_and_caps_the_picks():
    many = [_hit(f"Pagina {i}", distance=0.3) for i in range(8)]
    line = debug_line("En die dan?", "Wat is een IAMA?\nEn die dan?", many, [], many)

    assert "+ctx" in line
    assert "+4" in line
    assert len(line) <= 120, line


@pytest.mark.critical
@pytest.mark.anyio
async def test_the_nearest_chunk_stays_when_it_wins_only_the_vector_leg(monkeypatch):
    nearest = ChunkHit("ak_page", "best", "Beste", "/m/best", "MAATREGEL", "body", 0, "…", 0.15)
    both = [
        ChunkHit("ak_page", str(i), f"Maatregel {i}", f"/m/{i}", "MAATREGEL", "body", 0, "…", 0.3)
        for i in range(20)
    ]
    monkeypatch.setattr(retrieval_module, "get_bigo_client", lambda: FakeClient())
    monkeypatch.setattr(retrieval_module, "SessionLocal", _fake_sessionmaker())
    monkeypatch.setattr(retrieval_module, "search_vector", lambda *a, **k: [nearest, *both])
    monkeypatch.setattr(retrieval_module, "search_text", lambda *a, **k: both)
    monkeypatch.setattr(retrieval_module, "search_taxonomy", lambda *a, **k: [])

    hits = await retrieval_module.retrieve("Staan alle algoritmes in het register?")

    assert hits[0] == nearest
    assert len(hits) == retrieval_module.Rag().top_k


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_site_page_keeps_one_place_among_framework_pages(monkeypatch):
    framework = [
        ChunkHit("ak_page", str(i), f"Maatregel {i}", f"/m/{i}", "MAATREGEL", "body", 0, "…", 0.2)
        for i in range(20)
    ]
    site = ChunkHit(
        "ar_content", "Footer: Vragen", "Vragen", "/nl/footer/vragen", None, "answer7", 0, "…", 0.38
    )
    monkeypatch.setattr(retrieval_module, "get_bigo_client", lambda: FakeClient())
    monkeypatch.setattr(retrieval_module, "SessionLocal", _fake_sessionmaker())
    monkeypatch.setattr(retrieval_module, "search_vector", lambda *a, **k: [*framework, site])
    monkeypatch.setattr(retrieval_module, "search_text", lambda *a, **k: [])
    monkeypatch.setattr(retrieval_module, "search_taxonomy", lambda *a, **k: [])

    hits = await retrieval_module.retrieve("Waarom staat bij het ene algoritme meer informatie?")

    assert len(hits) == retrieval_module.Rag().top_k
    assert hits[-1] == site


@pytest.mark.critical
@pytest.mark.anyio
async def test_taxonomy_pages_follow_the_ranked_hits_without_duplicates(monkeypatch):
    """Een vraag naar 'alles over duurzaamheid' krijgt de getagde pagina's
    achter de gerangschikte treffers, en een pagina die daar al stond komt
    niet nog eens."""
    ranked = ChunkHit(
        "ak_page", "1", "Duurzaam inkopen", "/m/duurzaam", "MAATREGEL", "body", 0, "…"
    )
    tagged = [
        ChunkHit("ak_page", "1", "Duurzaam inkopen", "/m/duurzaam", "MAATREGEL", "summary", 0, "…"),
        ChunkHit("ak_page", "2", "Energiezuinig", "/m/energie", "MAATREGEL", "summary", 0, "…"),
    ]
    monkeypatch.setattr(retrieval_module, "get_bigo_client", lambda: FakeClient())
    monkeypatch.setattr(retrieval_module, "SessionLocal", _fake_sessionmaker())
    monkeypatch.setattr(retrieval_module, "search_vector", lambda *a, **k: [ranked])
    monkeypatch.setattr(retrieval_module, "search_text", lambda *a, **k: [])
    monkeypatch.setattr(retrieval_module, "search_taxonomy", lambda *a, **k: tagged)

    hits = await retrieval_module.retrieve("Wat is er over duurzaamheid?", [])

    assert [hit.path for hit in hits] == ["/m/duurzaam", "/m/energie"]
    assert hits[0].field == "body"


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_passed_in_session_is_reused_not_reopened(monkeypatch):
    """routing.route() already has a session open when it calls retrieve() for
    the lookup/similar/compare/evaluative path -- retrieve() must use that one
    instead of opening a second DB connection for the same chat turn."""

    def explode():
        raise AssertionError("SessionLocal() must not be called when a session is passed in")

    monkeypatch.setattr(retrieval_module, "SessionLocal", explode)
    seen_sessions = []

    def fake_search(session, *a, **k):
        seen_sessions.append(session)
        return []

    monkeypatch.setattr(retrieval_module, "search_vector", fake_search)
    monkeypatch.setattr(retrieval_module, "search_text", fake_search)
    monkeypatch.setattr(retrieval_module, "search_taxonomy", fake_search)

    caller_session = MagicMock()
    await retrieval_module.retrieve("vraag", query_vector=[0.0] * 1536, session=caller_session)

    assert seen_sessions == [caller_session, caller_session, caller_session]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_precomputed_vector_skips_the_embedding_call(monkeypatch):
    def explode():
        raise AssertionError("no embedding call expected")

    monkeypatch.setattr(retrieval_module, "get_bigo_client", explode)
    monkeypatch.setattr(retrieval_module, "search_vector", lambda *a, **k: [])
    monkeypatch.setattr(retrieval_module, "search_text", lambda *a, **k: [])
    monkeypatch.setattr(retrieval_module, "search_taxonomy", lambda *a, **k: [])

    assert await retrieval_module.retrieve("vraag", query_vector=[0.0] * 1536) == []


@pytest.mark.critical
def test_the_sql_reads_rag_chunk_and_never_the_old_table():
    for statement in (
        retrieval_module._VECTOR_SQL,
        retrieval_module._TEXT_SQL,
        retrieval_module._TAXONOMY_SQL,
    ):
        assert "rag_chunk" in str(statement)
        assert "ak_chunk" not in str(statement)
        assert "ak_page_id" not in str(statement)


def test_only_a_question_about_templates_asks_for_templates():
    """De grens van de vangnetregel: het woord moet er echt staan, anders zou
    elke vraag over een onderwerp dat toevallig ook een sjabloon heeft zijn
    publicaties kwijtraken."""
    assert retrieval_module._asks_for_templates("Welke sjablonen gaan over anonimiseren?")
    assert retrieval_module._asks_for_templates("Is er een sjabloon voor tekstanalyse?")
    assert not retrieval_module._asks_for_templates("Wat doet ChatAmsterdam?")
    assert not retrieval_module._asks_for_templates("Welke algoritmes gaan over anonimiseren?")


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_page_keeps_every_vector_hit_the_per_page_cap_dropped(monkeypatch):
    page = [
        ChunkHit("ak_page", "tijdlijn", "Tijdlijn", "/t", "PAGE", "body", i, "…", 0.19 + i / 100)
        for i in (4, 10, 8)
    ]
    others = [
        ChunkHit("ak_page", str(i), f"Vereiste {i}", f"/v/{i}", "VEREISTE", "body", 0, "…", 0.3)
        for i in range(20)
    ]
    monkeypatch.setattr(retrieval_module, "get_bigo_client", lambda: FakeClient())
    monkeypatch.setattr(retrieval_module, "SessionLocal", _fake_sessionmaker())
    monkeypatch.setattr(retrieval_module, "search_vector", lambda *a, **k: [*page, *others])
    monkeypatch.setattr(retrieval_module, "search_text", lambda *a, **k: page[:2])
    monkeypatch.setattr(retrieval_module, "search_taxonomy", lambda *a, **k: [])

    hits = await retrieval_module.retrieve("Geldt er een uitzondering voor bestaande systemen?")

    assert {h.chunk_index for h in hits if h.source_id == "tijdlijn"} == {4, 8, 10}


@pytest.mark.critical
def test_a_named_law_lists_its_requirements_but_a_dutch_word_does_not():
    assert retrieval_module.law_prefixes("Welke vereisten uit de AVG staan erin?") == ["avg"]
    assert retrieval_module.law_prefixes("Wat zeggen de Awb en de Woo?") == ["awb", "woo"]
    assert retrieval_module.law_prefixes("Is dat een bio-product volgens de AI-verordening?") == []
