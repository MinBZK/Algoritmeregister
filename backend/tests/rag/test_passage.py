import asyncio
from collections.abc import AsyncIterator
from urllib.parse import parse_qs, urlsplit

import pytest

from app.services.rag import chat as chat_module
from app.services.rag import passage
from app.services.rag.chat import build_sources
from app.services.rag.fusion import ChunkHit
from app.services.rag.ida_bridge import link_citations, to_ida_sse
from app.services.rag.passage import Passage, locate, page_blocks, passage_url
from app.services.rag.planner import Plan
from app.services.rag.routing import Routed

TITLE = "Hoog-risico-AI-systemen zijn voorzien van een risicobeheersysteem"

# Zoals de importer het rendert: begrippen als <abbr> midden in een zin.
BODY_HTML = """
<h2 id="vereiste">Vereiste</h2>
<p>Voor AI-systemen met een hoog <abbr title="kans maal ernst">risico</abbr> wordt een
systeem voor risicobeheer vastgesteld, uitgevoerd, gedocumenteerd en in stand gehouden.</p>
<h2 id="toelichting">Toelichting</h2>
<p>Het systeem voor risicobeheer moet bestaan uit een gepland iteratief proces.</p>
<ul><li>Het systeem wordt periodiek geëvalueerd en bijgewerkt door de organisatie.</li>
<li>Het systeem wordt periodiek geëvalueerd en bijgewerkt door een externe partij.</li></ul>
<h2 id="risico">Risico</h2>
<p>Het ontbreken van risicobeheer kan leiden tot schade aan gebruikers.</p>
"""


def _chunk(*lines: str) -> str:
    return "\n".join([TITLE, *lines])


def test_blocks_carry_the_nearest_heading_id():
    blocks = page_blocks(BODY_HTML)
    assert blocks[0].section == "vereiste"
    assert blocks[1].text.startswith("Voor AI-systemen met een hoog risico wordt")
    assert [b.section for b in blocks[-2:]] == ["risico", "risico"]


def test_passage_runs_from_a_paragraph_into_a_list_item():
    content = _chunk(
        "## Toelichting",
        "",
        "Het systeem voor risicobeheer moet bestaan uit een gepland iteratief proces.",
        "",
        "- Het systeem wordt periodiek geëvalueerd en bijgewerkt door een externe partij.",
    )
    found = locate(content, TITLE, page_blocks(BODY_HTML))
    assert found == Passage(
        "toelichting",
        "Het systeem voor risicobeheer moet bestaan",
        "en bijgewerkt door een externe partij.",
    )


def test_frontmatter_text_lands_in_the_section_the_page_shows_it_under():
    # Het veld "toelichting" uit de frontmatter staat op de pagina onder "Vereiste".
    content = _chunk("Voor AI-systemen met een hoog risico wordt een systeem voor risicobeheer")
    found = locate(content, TITLE, page_blocks(BODY_HTML))
    assert found is not None and found.section == "vereiste"


def test_repeated_opening_words_grow_until_they_are_unique():
    content = _chunk(
        "- Het systeem wordt periodiek geëvalueerd en bijgewerkt door een externe partij."
    )
    found = locate(content, TITLE, page_blocks(BODY_HTML))
    assert found is not None
    # De eerste zes woorden staan in beide lijstitems; pas bij tien is het er één.
    assert found.start == "Het systeem wordt periodiek geëvalueerd en bijgewerkt door een externe"


def test_text_that_is_not_on_the_page_gets_no_passage():
    content = _chunk(
        "vereiste", "Van toepassing op: aanbieder", "Deze zin is inmiddels herschreven."
    )
    assert locate(content, TITLE, page_blocks(BODY_HTML)) is None


def test_url_survives_a_markdown_link_and_round_trips():
    url = passage_url("/nl/algoritmekader/x", Passage("toelichting", "Artikel 9(1), lid", "a & b"))
    assert " " not in url and ")" not in url and "+" not in url
    parts = urlsplit(url)
    assert parts.fragment == "toelichting"
    assert parse_qs(parts.query) == {"bron_van": ["Artikel 9(1), lid"], "bron_tot": ["a & b"]}


def _page(html: str, tab: str | None = None):
    return passage._Page(html, tab)


def _hit(source_id: str, content: str, source_type: str = "ak_page") -> ChunkHit:
    return ChunkHit(
        source_type, source_id, TITLE, f"/nl/algoritmekader/{source_id}", None, "body", 0, content
    )


def test_best_hit_per_page_gets_the_url_and_sources_carry_it(monkeypatch):
    monkeypatch.setattr(
        passage, "_published", lambda hits, question: {"ak_page:1": _page(BODY_HTML)}
    )
    hits = [
        _hit("1", _chunk("Het ontbreken van risicobeheer kan leiden tot schade aan gebruikers.")),
        _hit(
            "1",
            _chunk("Het systeem voor risicobeheer moet bestaan uit een gepland iteratief proces."),
        ),
        _hit("9", "Onbekende pagina", source_type="publication"),
    ]
    urls = asyncio.run(passage.passage_urls(hits))
    assert list(urls) == ["ak_page:1"]
    assert urls["ak_page:1"].endswith("#risico")

    sources = build_sources(hits, {"ak_page:1": 1, "publication:9": 2}, urls)
    assert sources[0]["url"] == urls["ak_page:1"]
    assert sources[0]["path"] == "/nl/algoritmekader/1"
    assert sources[1]["url"] == "/nl/algoritmekader/9"


def test_a_failing_lookup_falls_back_to_plain_page_links(monkeypatch):
    def broken(hits, question):
        raise RuntimeError("database weg")

    monkeypatch.setattr(passage, "_published", broken)
    assert asyncio.run(passage.passage_urls([_hit("1", _chunk("iets"))])) == {}


@pytest.mark.anyio
async def test_the_widget_gets_the_passage_link_inline_and_in_the_source_list(monkeypatch):
    class Client:
        async def chat_stream(self, model, messages, max_tokens, temperature=None):
            class Response:
                async def aiter_lines(self):
                    yield 'data: {"choices":[{"delta":{"content":"Zonder risicobeheer schade [1]."}}]}'

            class Ctx:
                async def __aenter__(self):
                    return Response()

                async def __aexit__(self, *a):
                    return False

            return Ctx()

        async def chat(self, model, messages, max_tokens=None, temperature=None):
            return "[]"

    async def routed(plan, message, history):
        text = "Het ontbreken van risicobeheer kan leiden tot schade aan gebruikers."
        return Routed("general", "default", hits=[_hit("1", _chunk(text))])

    monkeypatch.setattr(
        passage, "_published", lambda hits, question: {"ak_page:1": _page(BODY_HTML)}
    )
    monkeypatch.setattr(chat_module, "get_bigo_client", lambda: Client())
    monkeypatch.setattr(chat_module, "route", routed)
    answer = chat_module.stream_answer("q", [], plan=Plan("general", (), None, "q"))
    sse: AsyncIterator[str] = to_ida_sse(link_citations(answer))
    frames = [frame async for frame in sse]
    text = "".join(line.removeprefix("data: ") for f in frames for line in f.split("\n"))

    chunk = _chunk("Het ontbreken van risicobeheer kan leiden tot schade aan gebruikers.")
    found = locate(chunk, TITLE, page_blocks(BODY_HTML))
    assert found is not None
    url = passage_url("/nl/algoritmekader/1", found)
    assert f"[1]({url} " in text
    assert f"({url})" in text.split("**Bronnen:**")[1]


GOAL = "Het bestrijden van fraude door bewoners bij dienstverlening bij Werk en Inkomen producten"


def test_an_algorithm_passage_opens_the_tab_of_its_field(monkeypatch):
    hit = ChunkHit(
        "publication",
        "18714832",
        "Fraudebestrijding",
        "/nl/algoritme/18714832",
        None,
        "goal",
        0,
        GOAL,
    )
    pages = {"publication:18714832": _page(f"<p>{GOAL}</p>", "verantwoordGebruik")}
    monkeypatch.setattr(passage, "_published", lambda hits, question: pages)
    url = asyncio.run(passage.passage_urls([hit]))["publication:18714832"]
    assert url.startswith("/nl/algoritme/18714832?bron_van=Het%20bestrijden%20van%20fraude")
    assert url.endswith("#verantwoordGebruik")


def test_the_tab_comes_from_the_layout_and_the_card_has_none():
    assert passage._tab_of("1.0", "goal") == "verantwoordGebruik"
    assert passage._tab_of("1.0", "source_data") == "werking"
    # De korte beschrijving staat in de kaart boven de tabbladen.
    assert passage._tab_of("1.0", "description_short") is None
    assert passage._tab_of(None, "goal") is None


def test_a_path_with_an_anchor_keeps_it_after_the_query():
    url = passage_url(
        "/nl/algoritmekader/woordenlijst#awb-86", Passage(None, "Algemene wet", "wet")
    )
    assert url.startswith("/nl/algoritmekader/woordenlijst?bron_van=Algemene%20wet")
    assert url.endswith("#awb-86")


def _source(kind: str, source_id: str, field: str, content: str, path: str) -> ChunkHit:
    return ChunkHit(kind, source_id, "Titel", path, None, field, 0, content)


def test_each_kind_of_source_links_to_where_its_page_shows_the_passage(monkeypatch):
    definition = "Algemene wet bestuursrecht, de regels voor besluiten van de overheid."
    answer = "In het Algoritmeregister staat informatie over algoritmes van de overheid."
    field = "Het algoritme in de software herkent en anonimiseert privacygevoelige informatie."
    hits = [
        _source(
            "ak_glossary",
            "86",
            "definition",
            f"Awb: {definition}",
            "/nl/algoritmekader/woordenlijst#awb-86",
        ),
        _source(
            "ar_content",
            "Footer: Vragen",
            "answer1",
            f"Wat is het register?\n{answer}",
            "/nl/footer/vragen",
        ),
        _source("sjabloon", "octobox", "goal", field, "/nl/sjablonen"),
        _source(
            "organisation",
            "gm0344",
            "profile",
            "Organisatie Gemeente Utrecht (gemeente).",
            "/nl/organisatie/gm0344",
        ),
    ]
    pages = {
        "ak_glossary:86": _page(definition, "awb-86"),
        "ar_content:Footer: Vragen": _page(f"<p>{answer}</p>", "question1"),
        "sjabloon:octobox": passage._Page(
            f"<p>{field}</p>", "verantwoordGebruik", "/nl/sjablonen/octobox"
        ),
    }
    monkeypatch.setattr(passage, "_published", lambda hits, question: pages)
    urls = asyncio.run(passage.passage_urls(hits))
    assert urls["ak_glossary:86"].startswith(
        "/nl/algoritmekader/woordenlijst?bron_van=Algemene%20wet"
    )
    assert urls["ak_glossary:86"].endswith("#awb-86")
    assert urls["ar_content:Footer: Vragen"].endswith("#question1")
    assert urls["sjabloon:octobox"].startswith("/nl/sjablonen/octobox?bron_van=Het%20algoritme")
    assert urls["sjabloon:octobox"].endswith("#verantwoordGebruik")
    assert "organisation:gm0344" not in urls


def test_faq_fields_open_their_question_and_other_fields_nothing():
    assert passage._faq_anchor("answer10") == "question10"
    assert passage._faq_anchor("question3") == "question3"
    assert passage._faq_anchor("content") is None


def test_only_groups_shown_on_their_page_get_a_passage():
    from app.services.rag.paths import ar_content_shown_on_path

    assert ar_content_shown_on_path("Footer: Vragen")
    assert not ar_content_shown_on_path("Organisatie-details")
    assert not ar_content_shown_on_path("Zoekbalk")


def _version(**fields):
    from types import SimpleNamespace

    return SimpleNamespace(standard_version="1.0", **fields)


def test_a_question_about_one_algorithm_marks_the_field_it_asks_about():
    version = _version(
        goal="<p>Fraude bestrijden.</p>", source_data="<p>Gegevens van Werk en Inkomen.</p>"
    )
    assert passage._asked_field(version, "Welke brongegevens gebruikt het?") == "source_data"
    assert passage._asked_field(version, "Wat is het doel?") == "goal"
    # Noemt de vraag geen veld, dan het doel; is dat leeg, de samenvatting.
    assert passage._asked_field(version, "Vertel er meer over") == "goal"
    assert (
        passage._asked_field(_version(description_short="<p>Kort.</p>"), "En verder?")
        == "description_short"
    )


def test_an_algorithm_record_source_gets_the_asked_field_and_its_tab(monkeypatch):
    version = _version(
        goal=f"<p>{GOAL}</p>",
        source_data="<p>Interne gegevens van Werk en Inkomen en het Inlichtingenbureau.</p>",
    )
    monkeypatch.setattr(passage, "load_published_version", lambda session, lars: version)
    monkeypatch.setattr(passage, "SessionLocal", lambda: _NoSession())
    record = ChunkHit(
        "publication",
        "18714832",
        "Fraudebestrijding",
        "/nl/algoritme/18714832",
        None,
        "record",
        0,
        "Naam: Fraudebestrijding",
    )
    url = asyncio.run(passage.passage_urls([record], "Welke brongegevens gebruikt het"))[
        "publication:18714832"
    ]
    assert url.startswith("/nl/algoritme/18714832?bron_van=Interne%20gegevens")
    assert url.endswith("#werking")


def test_each_kind_reads_the_text_and_anchor_its_own_page_shows(monkeypatch):
    from types import SimpleNamespace

    goal = f"<p>{GOAL}</p>"
    monkeypatch.setattr(
        passage,
        "load_published_version",
        lambda session, lars: _version(goal=goal) if lars == "1" else None,
    )
    monkeypatch.setattr(
        passage, "get_template_by_id", lambda standard, id, language: SimpleNamespace(goal=goal)
    )
    monkeypatch.setattr(passage, "_ar_content_body", lambda session, group, field: goal)
    session = SimpleNamespace(get=lambda model, key: SimpleNamespace(definition=goal))

    def page(kind, source_id, field, path="/nl"):
        return passage._page_of(session, _source(kind, source_id, field, GOAL, path), {}, "")

    tab = passage._tab_of("1.0", "goal")
    assert page("publication", "1", "goal") == passage._Page(goal, tab)
    assert page("publication", "2", "goal") is None
    assert page("sjabloon", "octobox", "goal") == passage._Page(goal, tab, "/nl/sjablonen/octobox")
    assert page("ak_glossary", "86", "definition", "/nl/woordenlijst#awb-86").section == "awb-86"
    assert page("ar_content", "Footer: Vragen", "answer1").section == "question1"
    assert page("ar_content", "Organisatie-details", "about") is None
    assert page("organisation", "gm0344", "profile") is None


class _NoSession:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, *a):
        class Rows:
            def tuples(self):
                return self

            def all(self):
                return []

        return Rows()
