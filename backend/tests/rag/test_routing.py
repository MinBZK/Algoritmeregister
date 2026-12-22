from contextlib import nullcontext
from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.schemas.organization import OrganisationNameMatch
from app.services.rag import routing
from app.services.rag.entities import OrganisationResolution, Resolution
from app.services.rag.fusion import ChunkHit, EntityHit
from app.services.rag.planner import Plan


def _entity(lars, title="Parkeercontrole", org="gm0363"):
    return EntityHit(
        "publication",
        lars,
        title,
        f"/nl/algoritme/{lars}",
        f"kaart {title}",
        organisation_code=org,
        organisation_name="Amsterdam",
    )


def _chunk(lars, field="goal"):
    return ChunkHit(
        "publication", lars, "Parkeercontrole", f"/nl/algoritme/{lars}", None, field, 0, "inhoud"
    )


@pytest.fixture
def quiet(monkeypatch):
    """Nothing here may embed or call the LLM unless a test says so."""

    async def explode(*a, **k):
        raise AssertionError("unexpected gateway call")

    monkeypatch.setattr(routing, "embed_query", explode)
    monkeypatch.setattr(routing, "retrieve", explode)
    monkeypatch.setattr(routing, "SessionLocal", lambda: nullcontext(SimpleNamespace()))
    return monkeypatch


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_count_without_organisation_is_the_register_total(quiet):
    calls = _register_search(quiet, ["L1"], 1509, indexed={"L1"})

    routed = await routing.route(
        Plan("aggregate", (), None, "Hoeveel algoritmes staan er in het register?"), "m", []
    )

    assert calls["query"].organisation is None
    assert routed.hits == []
    assert routed.fixed_answer == (
        "De zoekfunctie van het register vindt 1509 algoritmes in het register. "
        "Je vindt ze in het [overzicht met filters](/nl/algoritme)."
    )


def _organisation(quiet, match=None, candidates=()):
    quiet.setattr(
        routing,
        "resolve_organisation",
        lambda session, mention: OrganisationResolution(match, tuple(candidates)),
    )


_UTRECHT = OrganisationNameMatch(
    code="gemeente-utrecht", org_id="gm0344", name="Gemeente Utrecht", score=2.0
)


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_count_for_an_organisation_uses_the_register_search(quiet):
    _organisation(quiet, _UTRECHT)
    calls = _register_search(quiet, ["L1"], 45, indexed={"L1"})

    routed = await routing.route(
        Plan("aggregate", (), "gemeente Utrecht", "Hoeveel algoritmes heeft Utrecht?"), "m", []
    )

    assert calls["query"].organisation == "gm0344"
    assert routed.fixed_answer == (
        "De zoekfunctie van het register vindt 45 algoritmes met organisatie «Gemeente Utrecht». "
        "Je vindt ze in het [overzicht met filters](/nl/algoritme?organisation=gm0344)."
    )


@pytest.mark.critical
@pytest.mark.anyio
async def test_recent_never_touches_the_gateway_when_no_organisation_given(quiet):
    quiet.setattr(
        routing,
        "most_recent_publications",
        lambda s, organisation_code=None, **k: [_entity("L1", "Nieuwste"), _entity("L2", "Ouder")],
    )
    routed = await routing.route(
        Plan("recent", (), None, "Wat is het nieuwste algoritme?"), "m", []
    )
    assert routed.variant == "recent"
    assert [h.source_id for h in routed.hits] == ["L1", "L2"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_recent_scopes_the_index_on_the_slug_and_links_on_org_id(quiet):
    captured = {}

    def fake_recent(session, organisation_code=None, **k):
        captured["code"] = organisation_code
        return [_entity("L1", "Nieuwste")]

    _organisation(quiet, _UTRECHT)
    quiet.setattr(routing, "most_recent_publications", fake_recent)
    routed = await routing.route(
        Plan("recent", (), "Utrecht", "Wat is het nieuwste algoritme van Utrecht?"), "m", []
    )
    assert captured["code"] == "gemeente-utrecht"
    assert routed.overview == "/nl/algoritme?organisation=gm0344"


@pytest.mark.critical
@pytest.mark.anyio
async def test_out_of_scope_abstains_and_says_what_can_be_asked(quiet):
    routed = await routing.route(Plan("out_of_scope", (), None, "weer"), "m", [])
    answer = routed.fixed_answer or ""
    assert answer.startswith(routing.ABSTENTION) and routed.hits == []
    assert "Algoritmekader" in answer.removeprefix(routing.ABSTENTION)


@pytest.mark.anyio
async def test_small_talk_searches_nothing_and_is_not_refused(quiet):
    async def no_search(*_):
        raise AssertionError("op een begroeting valt niets te zoeken")

    quiet.setattr(routing, "embed_query", no_search)
    routed = await routing.route(Plan("chitchat", (), None, "Hoi"), "Hoi", [])
    assert (routed.variant, routed.hits, routed.fixed_answer) == ("chitchat", [], None)


@pytest.mark.critical
@pytest.mark.anyio
async def test_general_uses_chunk_retrieval(quiet):
    async def vec(q):
        return [0.0]

    async def hits(q, h, query_vector=None, session=None):
        return [_chunk("L1")]

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "retrieve", hits)
    routed = await routing.route(Plan("general", (), None, "Wat is een IAMA?"), "m", [])
    assert routed.variant == "default" and routed.hits == [_chunk("L1")]


@pytest.mark.critical
@pytest.mark.anyio
async def test_compare_loads_both_records_and_no_chunks(quiet):
    async def vec(q):
        return [0.0]

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(
        routing,
        "resolve",
        lambda s, m, v, entity_type=None, organisation_code=None: Resolution(
            _entity("L1" if m == "A" else "L2", m), ()
        ),
    )
    quiet.setattr(routing, "load_published_version", lambda s, lars: SimpleNamespace(name=lars))
    quiet.setattr(routing, "publication_record", lambda v: f"record {v.name}")
    routed = await routing.route(Plan("compare", ("A", "B"), None, "Vergelijk A met B"), "m", [])
    assert routed.variant == "compare"
    assert [(h.source_id, h.field, h.content) for h in routed.hits] == [
        ("L1", "record", "record L1"),
        ("L2", "record", "record L2"),
    ]


@pytest.mark.critical
@pytest.mark.anyio
async def test_compare_with_one_unresolved_degrades_to_lookup(quiet):
    async def vec(q):
        return [0.0]

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "own_chunks", lambda s, source_type, source_id, v: [])
    quiet.setattr(
        routing,
        "resolve",
        lambda s, m, v, entity_type=None, organisation_code=None: Resolution(
            _entity("L1") if m == "A" else None, ()
        ),
    )
    quiet.setattr(routing, "load_published_version", lambda s, lars: SimpleNamespace(name="A"))
    quiet.setattr(routing, "publication_record", lambda v: "record A")
    routed = await routing.route(Plan("compare", ("A", "B"), None, "Vergelijk A met B"), "m", [])
    assert (
        routed.variant == "lookup" and routed.preamble == "Ik kon «B» niet vinden in het register."
    )


@pytest.mark.critical
@pytest.mark.anyio
async def test_lookup_reads_its_own_chunks_in_the_open_session(quiet):
    """route() already has a SessionLocal() open for this branch -- own_chunks()
    must reuse it rather than opening a second DB connection for one chat turn."""

    async def vec(q):
        return [0.0]

    captured = {}

    def capture_resolve(s, m, v, entity_type=None, organisation_code=None):
        captured["resolve_session"] = s
        return Resolution(_entity("L1"), ())

    def capture_session(s, source_type, source_id, v):
        captured["chunks_session"] = s
        return []

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "own_chunks", capture_session)
    quiet.setattr(routing, "resolve", capture_resolve)
    quiet.setattr(routing, "load_published_version", lambda s, lars: SimpleNamespace(name="A"))
    quiet.setattr(routing, "publication_record", lambda v: "record A")

    routed = await routing.route(Plan("lookup", ("A",), None, "Wat doet A?"), "m", [])

    assert routed.variant == "lookup"
    assert captured["chunks_session"] is not None
    assert captured["chunks_session"] is captured["resolve_session"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_ambiguous_entity_yields_a_fixed_choice_list(quiet):
    async def vec(q):
        return [0.0]

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(
        routing,
        "resolve",
        lambda s, m, v, entity_type=None, organisation_code=None: Resolution(
            None, (_entity("L1", "Fraude A"), _entity("L2", "Fraude B"))
        ),
    )
    routed = await routing.route(Plan("lookup", ("het fraude-algoritme",), None, "q"), "m", [])
    assert routed.fixed_answer.startswith(routing.AMBIGUOUS_INTRO)  # ty:ignore[unresolved-attribute]
    assert "[Fraude A](/nl/algoritme/L1) (Amsterdam)" in routed.fixed_answer  # ty:ignore[unsupported-operator]
    assert [h.source_id for h in routed.hits] == ["L1", "L2"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_similar_excludes_the_entity_itself(quiet):
    async def vec(q):
        return [0.0]

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(
        routing,
        "resolve",
        lambda s, m, v, entity_type=None, organisation_code=None: Resolution(_entity("L1"), ()),
    )
    quiet.setattr(
        routing,
        "similar_publications",
        lambda s, lars, limit=5: [_entity("L1"), _entity("L2", "B"), _entity("L3", "C")],
    )
    routed = await routing.route(Plan("similar", ("Parkeercontrole",), None, "q"), "m", [])
    assert routed.variant == "similar"
    assert [h.source_id for h in routed.hits] == ["L1", "L2", "L3"]
    assert routed.hits[0].field == "card"  # the anchor comes first so the model can name it


@pytest.mark.critical
@pytest.mark.anyio
async def test_evaluative_sets_the_preamble_and_only_that_entitys_chunks(quiet):
    async def vec(q):
        return [0.0]

    def own(s, source_type, source_id, v):
        return [_chunk(source_id, "impact"), _chunk(source_id, "goal")]

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "own_chunks", own)
    quiet.setattr(
        routing,
        "resolve",
        lambda s, m, v, entity_type=None, organisation_code=None: Resolution(_entity("L1"), ()),
    )
    routed = await routing.route(Plan("evaluative", ("Parkeercontrole",), None, "q"), "m", [])
    assert routed.variant == "evaluative"
    assert routed.preamble == routing.EVALUATIVE_PREAMBLE.format(organisatie="Amsterdam")
    assert [(h.source_id, h.field) for h in routed.hits] == [("L1", "card"), ("L1", "impact")]


@pytest.mark.critical
@pytest.mark.anyio
async def test_the_evaluative_preamble_escapes_the_organisation_name(quiet):
    """Inline code reaches the widget's sink unescaped."""

    async def vec(q):
        return [0.0]

    hostile = replace(_entity("L1"), organisation_name='`<meta http-equiv="refresh">`')
    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "own_chunks", lambda s, source_type, source_id, v: [])
    quiet.setattr(
        routing,
        "resolve",
        lambda s, m, v, entity_type=None, organisation_code=None: Resolution(hostile, ()),
    )
    routed = await routing.route(Plan("evaluative", ("Parkeercontrole",), None, "q"), "m", [])

    assert routed.preamble is not None
    assert "\\`\\<meta" in routed.preamble
    assert "`<meta" not in routed.preamble


def _register_search(quiet, lars: list[str], total: int, indexed: set[str]):
    calls = {}

    def search(query, session, language):
        calls["query"] = query
        return SimpleNamespace(results=[SimpleNamespace(lars=x) for x in lars], total_count=total)

    class Repository:
        def __init__(self, session):
            """De dubbel bewaart de sessie niet: de testen zetten de antwoorden
            rechtstreeks in de methoden hieronder, er gaat niets naar de database."""

        def get(self, _entity_type, entity_id):
            return _entity(entity_id) if entity_id in indexed else None

    quiet.setattr(routing, "perform_smart_search", search)
    quiet.setattr(routing, "RagEntityRepository", Repository)
    return calls


@pytest.mark.critical
@pytest.mark.anyio
@pytest.mark.parametrize("intent", ["search", "recent"])
async def test_a_filter_question_uses_the_register_search_and_its_total(quiet, intent):
    calls = _register_search(quiet, ["L1", "L2"], 41, indexed={"L1"})
    filters = {"publicationcategory": "Hoog-risico AI-systeem"}

    routed = await routing.route(Plan(intent, (), None, "q", filters), "m", [])

    assert calls["query"].publicationcategory == "Hoog-risico AI-systeem"
    assert (routed.variant, routed.total, [h.source_id for h in routed.hits]) == (
        "filter",
        41,
        ["L1"],
    )
    assert routed.overview == "/nl/algoritme?publicationcategory=Hoog-risico%20AI-systeem"
    assert routed.criteria == "publicatiecategorie «Hoog-risico AI-systeem»"
    assert routed.preamble == (
        "De zoekfunctie van het register vindt 41 algoritmes met publicatiecategorie "
        "«Hoog-risico AI-systeem»."
    )


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_filter_without_results_says_so_and_links_the_filter(quiet):
    _register_search(quiet, [], 0, indexed=set())

    routed = await routing.route(
        Plan("search", (), None, "q", {"status": "Buiten gebruik"}), "m", []
    )

    assert routed.fixed_answer == routing.NO_FILTER_RESULTS.format(
        link="/nl/algoritme?status=Buiten%20gebruik"
    )


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_topic_alone_is_not_a_filter(quiet):
    _register_search(quiet, ["L1"], 1, indexed={"L1"})

    async def vec(q):
        return [0.0]

    async def chunks(*a, **k):
        return []

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "retrieve", chunks)
    routed = await routing.route(Plan("general", (), None, "q", {"searchtext": "fraude"}), "m", [])

    assert routed.variant == "default"


@pytest.mark.critical
@pytest.mark.anyio
@pytest.mark.parametrize("intent", ["search", "recent", "aggregate"])
async def test_an_unknown_organisation_is_said_instead_of_searching_the_whole_register(
    quiet, intent
):
    async def vec(q):
        return [0.0]

    quiet.setattr(routing, "embed_query", vec)
    _organisation(quiet)
    routed = await routing.route(Plan(intent, (), "Gemeente Atlantis", "q"), "m", [])

    assert routed.fixed_answer == routing.NOT_FOUND_ORGANISATION.format(mention="Gemeente Atlantis")
    assert routed.hits == []


@pytest.mark.critical
@pytest.mark.anyio
async def test_an_ambiguous_organisation_asks_which_one(quiet):
    provincie = OrganisationNameMatch(
        code="provincie-utrecht", org_id="pv26", name="Provincie Utrecht", score=2.0
    )
    _organisation(quiet, candidates=[_UTRECHT, provincie])

    routed = await routing.route(
        Plan("search", (), "Utrecht", "q", {"publicationcategory": "Hoog-risico AI-systeem"}),
        "m",
        [],
    )

    assert routed.fixed_answer == (
        f"{routing.AMBIGUOUS_ORGANISATION}\n"
        "- [Gemeente Utrecht](/nl/organisatie/gemeente-utrecht)\n"
        "- [Provincie Utrecht](/nl/organisatie/provincie-utrecht)"
    )


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_named_provider_is_searched_as_the_stored_value(quiet):
    calls = _register_search(quiet, ["L1"], 74, indexed={"L1"})
    quiet.setattr(
        routing,
        "resolve_filter_value",
        lambda session, key, mention: "Centric Netherlands BV",
    )
    plan = Plan("search", (), None, "q", {"provider": "Centric", "open_source": "true"})

    routed = await routing.route(plan, "m", [])

    assert calls["query"].provider == "Centric Netherlands BV"
    assert routed.overview == "/nl/algoritme?open_source=true&provider=Centric%20Netherlands%20BV"
    assert routed.criteria == "leverancier «Centric Netherlands BV», open source"


@pytest.mark.critical
@pytest.mark.anyio
async def test_an_unknown_provider_is_said_instead_of_ignored(quiet):
    _register_search(quiet, ["L1"], 1, indexed={"L1"})
    quiet.setattr(routing, "resolve_filter_value", lambda session, key, mention: None)

    routed = await routing.route(Plan("search", (), None, "q", {"provider": "Acme"}), "m", [])

    assert routed.fixed_answer == routing.NOT_FOUND_FILTER.format(
        label="de leverancier", mention="Acme"
    )


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_statistic_per_organisation_type_tables_counts_and_who_has_not_published(quiet):
    class Repository:
        def __init__(self, session):
            """De dubbel bewaart de sessie niet: de testen zetten de antwoorden
            rechtstreeks in de methoden hieronder, er gaat niets naar de database."""

        def published_counts_per_organisation(self, org_type):
            assert org_type == routing.OrgType.provincie
            return [("Provincie Groningen", "pv20", 15), ("Provincie Limburg", "pv31", 3)]

    everyone = [
        SimpleNamespace(name=n, org_id=i)
        for n, i in [
            ("Provincie Groningen", "pv20"),
            ("Provincie Limburg", "pv31"),
            ("Provincie Overijssel", "pv23"),
        ]
    ]
    quiet.setattr(routing, "OrganisationRepository", Repository)
    quiet.setattr(
        routing,
        "governmental_organisations_from_csv",
        lambda t: {o.org_id: o for o in everyone},
    )

    routed = await routing.route(
        Plan("statistic", (), None, "q", {"organisationtype": "provincie"}, "per_organisatie"),
        "m",
        [],
    )

    content = routed.hits[0].content
    assert routed.variant == "statistic" and routed.hits[0].path == "/nl/dashboard"
    assert "met gepubliceerde algoritmes: 2, samen 18 algoritmes" in content
    assert "| Provincie Groningen | 15 |" in content
    assert "Nog geen gepubliceerde algoritmes: Provincie Overijssel." in content


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_trend_without_data_says_so(quiet):
    quiet.setattr(routing, "_per_month", lambda session: None)

    routed = await routing.route(Plan("statistic", (), None, "q", {}, "per_maand"), "m", [])

    assert routed.fixed_answer == routing.NO_DASHBOARD_DATA


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_lookup_without_a_found_name_reads_cards_and_the_text_itself(quiet):
    """De kaart noemt doel en status, niet hoe een mens ingrijpt of welke gegevens
    een algoritme gebruikt. Op een vraag naar inhoud zonder herkenbare naam kreeg
    het model alleen kaarten en weigerde het, terwijl de tekst in de index staat."""

    async def vec(q):
        return [0.0]

    async def hits(q, h, query_vector=None, session=None):
        return [_chunk("L1", "risks"), _chunk("L9", "goal")]

    class Repository:
        def __init__(self, session):
            """De dubbel bewaart de sessie niet: de testen zetten de antwoorden
            rechtstreeks in de methoden hieronder, er gaat niets naar de database."""

        def search(self, *_args, **_kwargs):
            return [_entity("L1", "Zwartlakken")]

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "retrieve", hits)
    quiet.setattr(routing, "RagEntityRepository", Repository)

    routed = await routing.route(
        Plan("lookup", (), None, "Wat is zwartlakken als algoritme?"), "m", []
    )

    assert routed.variant == "default"
    assert [(h.source_id, h.field) for h in routed.hits] == [
        ("L1", "card"),
        ("L1", "risks"),
        ("L9", "goal"),
    ]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_search_without_a_name_still_lists_cards(quiet):
    async def vec(q):
        return [0.0]

    class Repository:
        def __init__(self, session):
            """De dubbel bewaart de sessie niet: de testen zetten de antwoorden
            rechtstreeks in de methoden hieronder, er gaat niets naar de database."""

        def search(self, *_args, **_kwargs):
            return [_entity("L1", "Zwartlakken")]

    async def geen_chunks(*_args, **_kwargs):
        return []

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "RagEntityRepository", Repository)
    quiet.setattr(routing, "retrieve", geen_chunks)

    routed = await routing.route(Plan("search", (), None, "Welke chatbots zijn er?"), "m", [])

    assert routed.variant == "search"
    assert [h.source_id for h in routed.hits] == ["L1"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_named_organisation_scopes_which_algorithm_is_meant(quiet):
    """'Meldingen openbare ruimte van Gemeente Almere' koos zonder deze begrenzing
    de gelijknamige publicatie van een andere gemeente, en antwoordde met
    bronvermelding over de verkeerde organisatie."""

    async def vec(q):
        return [0.0]

    captured = {}

    def capture(session, mention, vector, entity_type=None, organisation_code=None):
        captured["organisation_code"] = organisation_code
        return Resolution(_entity("L1", "Meldingen openbare ruimte", org="gm0034"), ())

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "resolve", capture)
    _organisation(
        quiet,
        OrganisationNameMatch(
            code="gemeente-almere", org_id="gm0034", name="Gemeente Almere", score=2.0
        ),
    )
    quiet.setattr(routing, "own_chunks", lambda s, source_type, source_id, v: [])
    quiet.setattr(routing, "load_published_version", lambda s, lars: SimpleNamespace(name="A"))
    quiet.setattr(routing, "publication_record", lambda v: "record A")

    routed = await routing.route(
        Plan(
            "lookup",
            ("Meldingen openbare ruimte",),
            "Gemeente Almere",
            "Hoe grijpt een mens in bij Meldingen openbare ruimte van Gemeente Almere?",
        ),
        "m",
        [],
    )

    assert captured["organisation_code"] == "gemeente-almere"
    assert routed.variant == "lookup"


@pytest.mark.critical
@pytest.mark.anyio
async def test_an_organisation_without_its_own_page_is_searched_in_the_register(quiet):
    async def vec(q):
        return [0.0]

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(
        routing,
        "resolve",
        lambda s, m, v, entity_type=None, organisation_code=None: Resolution(None, ()),
    )
    _organisation(quiet, _UTRECHT)
    calls = _register_search(quiet, ["L1"], 12, indexed={"L1"})

    routed = await routing.route(
        Plan("organisation", ("Gemeente Utrecht",), "Gemeente Utrecht", "q"), "m", []
    )

    assert calls["query"].organisation == "gm0344"
    assert (routed.variant, routed.total) == ("filter", 12)


@pytest.mark.critical
@pytest.mark.anyio
async def test_an_organisation_name_no_column_holds_stays_general_retrieval(quiet):
    async def vec(q):
        return [0.0]

    async def hits(q, h, query_vector=None, session=None):
        return [_chunk("L1")]

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "retrieve", hits)
    quiet.setattr(
        routing,
        "resolve",
        lambda s, m, v, entity_type=None, organisation_code=None: Resolution(None, ()),
    )
    _organisation(quiet)

    routed = await routing.route(
        Plan("organisation", ("de belastingdienst",), "de fiscus", "Wat doet de fiscus?"), "m", []
    )

    assert routed.variant == "default" and routed.hits == [_chunk("L1")]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_known_organisation_name_finds_its_page_without_a_vector_match(quiet):
    async def vec(q):
        return [0.0]

    class Repository:
        def __init__(self, session):
            """De dubbel bewaart de sessie niet: de testen zetten de antwoorden
            rechtstreeks in de methoden hieronder, er gaat niets naar de database."""

        def get(self, entity_type, entity_id):
            return EntityHit(
                entity_type, entity_id, "Gemeente Utrecht", f"/nl/organisatie/{entity_id}", "kaart"
            )

        def publications_of(self, _code):
            return [_entity("L1")]

    quiet.setattr(routing, "embed_query", vec)
    _organisation(quiet, _UTRECHT)
    quiet.setattr(routing, "RagEntityRepository", Repository)
    quiet.setattr(routing, "resolve", None)

    routed = await routing.route(
        Plan("organisation", ("UWV",), "UWV", "Welke algoritmes gebruikt het UWV?"), "m", []
    )

    assert routed.variant == "organisation"
    assert [h.path for h in routed.hits] == ["/nl/organisatie/gemeente-utrecht", "/nl/algoritme/L1"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_search_adds_publications_the_cards_missed(quiet):
    """Een kaart draagt geen veldteksten. Een vraag die een algoritme aanwijst op
    wat het doet vond de juiste publicatie daardoor nooit, en of dat gebeurde hing
    af van of de planner 'search' of 'lookup' zei."""

    async def vec(q):
        return [0.0]

    class Repository:
        def __init__(self, session):
            """De dubbel bewaart de sessie niet: de testen zetten de antwoorden
            rechtstreeks in de methoden hieronder, er gaat niets naar de database."""

        def search(self, *_args, **_kwargs):
            return [_entity("L1", "Al bekend")]

    async def chunks(*_args, **_kwargs):
        # L1 zit al als kaart in het antwoord; L2 niet.
        return [_chunk("L1"), _chunk("L2")]

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "RagEntityRepository", Repository)
    quiet.setattr(routing, "retrieve", chunks)

    routed = await routing.route(Plan("search", (), None, "Welk algoritme doet X?"), "m", [])

    bronnen = [(hit.source_type, hit.source_id) for hit in routed.hits]
    assert ("publication", "L2") in bronnen, "de gemiste publicatie hoort erbij te komen"
    # Dezelfde publicatie twee keer zou hem als twee bronnen laten tellen.
    assert len(bronnen) == len(set(bronnen))


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_general_question_naming_an_algorithm_gets_it_next_to_the_framework(quiet):
    framework = ChunkHit(
        "ak_page", "7", "DPIA", "/nl/algoritmekader/dpia", "HULPMIDDEL", "body", 0, "…", 0.3
    )

    async def vec(q):
        return [0.0]

    async def general(*a, **k):
        return [framework]

    def organisation(session, mention):
        found = SimpleNamespace(code="politie") if mention == "politie" else None
        return SimpleNamespace(match=found, candidates=())

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "retrieve", general)
    quiet.setattr(routing, "resolve_organisation", organisation)
    quiet.setattr(
        routing,
        "resolve",
        lambda s, m, v, entity_type=None, organisation_code=None: Resolution(
            _entity("L1", "CATCH") if m == "CATCH" else None, ()
        ),
    )
    quiet.setattr(routing, "own_chunks", lambda s, source_type, source_id, v: [_chunk("L1")])
    quiet.setattr(routing, "load_published_version", lambda s, lars: SimpleNamespace(name="CATCH"))
    quiet.setattr(routing, "publication_record", lambda v: "record CATCH")

    plan = Plan(
        "general", ("politie", "CATCH"), None, "Wat is een GEB en wanneer is die verplicht?"
    )
    routed = await routing.route(plan, "m", [])

    assert routed.variant == "combined"
    assert [h.source_type for h in routed.hits] == ["publication", "publication", "ak_page"]

    evaluative = replace(plan, intent="evaluative")
    routed = await routing.route(evaluative, "Voldoet CATCH aan de AI-verordening?", [])
    assert routed.variant == "combined" and "Ik beoordeel niet" in str(routed.preamble)
    routed = await routing.route(evaluative, "Is CATCH eerlijk?", [])
    assert routed.variant == "evaluative"


@pytest.mark.critical
@pytest.mark.anyio
async def test_an_organisation_among_the_entities_scopes_the_algorithm_name(quiet):
    async def vec(q):
        return [0.0]

    async def general(*a, **k):
        return []

    def organisation(session, mention):
        found = SimpleNamespace(code="gemeente-emmen") if mention == "Gemeente Emmen" else None
        return SimpleNamespace(match=found, candidates=())

    def scoped(s, m, v, entity_type=None, organisation_code=None):
        hit = (
            _entity("L9", "eDiensten Burgerzaken")
            if organisation_code == "gemeente-emmen"
            else None
        )
        return Resolution(hit, ())

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "retrieve", general)
    quiet.setattr(routing, "resolve_organisation", organisation)
    quiet.setattr(routing, "resolve", scoped)
    quiet.setattr(routing, "own_chunks", lambda s, source_type, source_id, v: [])
    quiet.setattr(routing, "load_published_version", lambda s, lars: SimpleNamespace(name="e"))
    quiet.setattr(routing, "publication_record", lambda v: "record")
    quiet.setattr(routing, "_naming_the_algorithm", lambda s, title: [])

    plan = Plan("general", ("eDiensten Burgerzaken", "Gemeente Emmen"), None, "Wat zegt het kader?")
    routed = await routing.route(plan, "m", [])

    assert routed.variant == "combined" and routed.hits[0].source_id == "L9"


@pytest.mark.critical
@pytest.mark.anyio
async def test_the_framework_is_searched_without_the_algorithm_name(quiet):
    asked = []

    async def vec(q):
        return [0.0]

    async def general(query, history, **k):
        asked.append(query)
        return []

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "retrieve", general)
    quiet.setattr(
        routing,
        "resolve_organisation",
        lambda s, m: SimpleNamespace(match=None, candidates=()),
    )
    quiet.setattr(
        routing,
        "resolve",
        lambda s, m, v, entity_type=None, organisation_code=None: Resolution(_entity("L1", m), ()),
    )
    quiet.setattr(routing, "own_chunks", lambda s, source_type, source_id, v: [])
    quiet.setattr(routing, "load_published_version", lambda s, lars: SimpleNamespace(name="x"))
    quiet.setattr(routing, "_naming_the_algorithm", lambda s, title: [])
    quiet.setattr(routing, "publication_record", lambda v: "record")

    question = "Welke AVG-vereisten gelden voor het algoritme 'Documentcheck'?"
    await routing.route(Plan("general", ("Documentcheck",), None, question), "m", [])

    assert asked == ["Welke AVG-vereisten gelden voor het algoritme?"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_the_oldest_algorithm_is_asked_oldest_first(quiet):
    asked = {}

    def fake_recent(session, organisation_code=None, oldest=False):
        asked["oldest"] = oldest
        return [_entity("L1", "CROW - wegbeheersystematiek")]

    quiet.setattr(routing, "most_recent_publications", fake_recent)
    await routing.route(Plan("recent", (), None, "Wat is het oudste algoritme?"), "m", [])
    assert asked == {"oldest": True}


@pytest.mark.critical
def test_the_framework_counts_are_a_table_per_kind_and_per_law():
    pages = [
        ("VEREISTE", "/voldoen-aan-wetten-en-regels/vereisten/aia-01-x"),
        ("VEREISTE", "/voldoen-aan-wetten-en-regels/vereisten/aia-02-y"),
        ("VEREISTE", "/voldoen-aan-wetten-en-regels/vereisten/avg-01-z"),
        ("MAATREGEL", "/voldoen-aan-wetten-en-regels/maatregelen/0-org-01"),
        ("PAGE", "/over"),
    ]
    table = routing.framework_counts(pages)

    assert "| Vereisten | 3 |" in table and "| Maatregelen | 1 |" in table
    assert "| AI-verordening | 2 |" in table and "| AVG | 1 |" in table
    assert "Hulpmiddelen | 0" in table


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_count_question_about_the_framework_gets_the_count_table_first(quiet):
    table = ChunkHit(
        "dashboard", "algoritmekader", "Algoritmekader in cijfers", "/x", None, "table", 0, "…"
    )

    async def vec(q):
        return [0.0]

    async def general(*a, **k):
        return []

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "retrieve", general)
    quiet.setattr(routing, "_framework_counts_hit", lambda: table)

    question = "Hoeveel vereisten staan er in het Algoritmekader?"
    routed = await routing.route(Plan("general", (), None, question), question, [])

    assert routed.hits == [table]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_framework_page_that_names_the_algorithm_comes_first(quiet):
    named = ChunkHit(
        "ak_page", "7", "Geautomatiseerde risicoselectie", "/r", "PAGE", "body", 18, "…"
    )
    general = ChunkHit("ak_page", "1", "Over het Algoritmekader", "/o", "PAGE", "body", 0, "…")

    async def vec(q):
        return [0.0]

    async def retrieved(*a, **k):
        return [general]

    quiet.setattr(routing, "embed_query", vec)
    quiet.setattr(routing, "retrieve", retrieved)
    quiet.setattr(
        routing, "resolve_organisation", lambda s, m: SimpleNamespace(match=None, candidates=())
    )
    quiet.setattr(
        routing,
        "resolve",
        lambda s, m, v, entity_type=None, organisation_code=None: Resolution(_entity("L1", m), ()),
    )
    quiet.setattr(routing, "own_chunks", lambda s, source_type, source_id, v: [])
    quiet.setattr(routing, "load_published_version", lambda s, lars: SimpleNamespace(name="x"))
    quiet.setattr(routing, "publication_record", lambda v: "record")
    quiet.setattr(routing, "_naming_the_algorithm", lambda s, title: [named])

    plan = Plan("general", ("Risicoscan",), None, "Wat zegt het kader over de Risicoscan?")
    routed = await routing.route(plan, "m", [])

    assert [h.title for h in routed.hits[1:]] == [named.title, general.title]
