import codecs
import json
import re
import time
from collections.abc import AsyncIterator

import pytest

from app.services.rag.chat import BUSY_MESSAGE
from app.services.rag.ida_bridge import (
    WELCOME_MESSAGE,
    answer_for_history,
    history_for_prompt,
    link_citations,
    to_ida_sse,
    welcome_chunks,
)


async def _gen(*chunks: str) -> AsyncIterator[str]:
    for chunk in chunks:
        yield chunk


async def _collect(chunks: AsyncIterator[str]) -> list[str]:
    stream: AsyncIterator[str] = to_ida_sse(chunks)
    return [item async for item in stream]


def _decode(frame: str) -> str:
    body = frame.removesuffix("\n\n")
    return "\n".join(line.removeprefix("data: ") for line in body.split("\n"))


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_multi_line_answer_produces_multiple_data_lines_and_ends_with_done():
    frames = await _collect(_gen("Hallo", " wereld"))

    assert frames == ["data: Hallo wereld\n\n", "data: [DONE]\n\n"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_newline_inside_a_delta_becomes_an_extra_data_line():
    frames = await _collect(_gen("regel 1\nregel 2"))

    assert frames[0] == "data: regel 1\ndata: regel 2\n\n"


@pytest.mark.critical
@pytest.mark.anyio
async def test_short_deltas_are_batched_without_losing_any_of_them():
    frames = await _collect(_gen("Hallo", "Hallo", " wereld"))

    assert frames == ["data: HalloHallo wereld\n\n", "data: [DONE]\n\n"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_token_stream_is_batched_into_far_fewer_frames_than_deltas():
    deltas = ["x"] * 400
    frames = await _collect(_gen(*deltas))

    payload = "".join(_decode(frame) for frame in frames[:-1])
    assert payload == "x" * 400
    assert len(frames) < 20


@pytest.mark.critical
@pytest.mark.anyio
async def test_sources_become_a_bronnen_markdown_list_in_n_order():
    sources = [
        {"n": 2, "title": "Tweede", "url": "/algoritmekader/twee", "page_type": "MAATREGEL"},
        {"n": 1, "title": "Eerste", "url": "/algoritmekader/een", "page_type": "VEREISTE"},
    ]
    frames = await _collect(_gen("antwoord", f"[SOURCES]{json.dumps(sources)}"))

    assert _decode(frames[-2]) == (
        "\n\n**Bronnen:**\n"
        "- **[1]** [Eerste](/algoritmekader/een) · vereiste\n"
        "- **[2]** [Tweede](/algoritmekader/twee) · maatregel"
    )


@pytest.mark.critical
@pytest.mark.anyio
async def test_sources_are_deduplicated_by_url():
    sources = [
        {"n": 1, "title": "Eerste", "url": "/algoritmekader/een"},
        {"n": 2, "title": "Eerste dubbel", "url": "/algoritmekader/een"},
    ]
    frames = await _collect(_gen("antwoord", f"[SOURCES]{json.dumps(sources)}"))

    bronnen = _decode(next(f for f in frames if "Bronnen" in f))
    assert len([line for line in bronnen.splitlines() if line.startswith("- ")]) == 1


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_source_without_a_url_keeps_its_marker_in_the_list():
    sources = [
        {"n": 1, "title": "Begrip zonder pagina", "url": None},
        {"n": 2, "title": "Wel een pagina", "url": "/algoritmekader/iets"},
    ]
    frames = await _collect(_gen("antwoord", f"[SOURCES]{json.dumps(sources)}"))

    bronnen = next(f for f in frames if "Bronnen" in f)
    # Beide markers moeten terug te vinden zijn; alleen de tweede is een link.
    assert "**[1]** Begrip zonder pagina" in bronnen
    assert "**[2]** [Wel een pagina](/algoritmekader/iets)" in bronnen


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_source_without_a_url_is_listed_without_a_link():
    """Eerder werd zo'n bron overgeslagen, waardoor het antwoord naar een [n]
    verwees die in de bronnenlijst ontbrak.

    Begrippen hebben inmiddels wel een url (naar de woordenlijst), maar een
    chunk die nog niet opnieuw geindexeerd is heeft nog geen path -- dus deze
    terugval blijft nodig.
    """
    sources = [{"n": 1, "title": "Begrip", "url": None}]
    frames = await _collect(_gen("antwoord", f"[SOURCES]{json.dumps(sources)}"))

    assert _decode(frames[-2]) == "\n\n**Bronnen:**\n- **[1]** Begrip"


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_glossary_source_reaches_the_wire_as_a_link():
    """Het punt van het path op een glossary-chunk: de bron moet als link in de
    bronnenlijst belanden, niet als kale tekst.
    """
    sources = [
        {"n": 1, "title": "Awb", "url": "/nl/algoritmekader/woordenlijst#awb-87"},
    ]
    frames = await _collect(_gen("antwoord", f"[SOURCES]{json.dumps(sources)}"))

    assert _decode(frames[-2]) == (
        "\n\n**Bronnen:**\n- **[1]** [Awb](/nl/algoritmekader/woordenlijst#awb-87)"
    )


@pytest.mark.critical
@pytest.mark.anyio
async def test_status_never_reaches_the_wire():
    frames = await _collect(_gen('[STATUS]{"retrieved": 3, "sources": 2}', "antwoord"))

    assert frames == ["data: antwoord\n\n", "data: [DONE]\n\n"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_busy_gateway_ends_with_the_busy_error_instead_of_the_text():
    frames = await _collect(_gen(BUSY_MESSAGE, '[STATUS]{"outcome": "busy", "error": 429}'))

    assert frames == ["data: [ERROR:busy]\n\n"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_busy_halfway_keeps_the_text_so_far_and_ends_with_the_busy_error():
    frames = await _collect(_gen("Het antwoord begint", " en" + BUSY_MESSAGE))

    assert frames == ["data: Het antwoord begint en\n\n", "data: [ERROR:busy]\n\n"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_the_welcome_path_emits_the_greeting_without_calling_the_llm():
    stream: AsyncIterator[str] = to_ida_sse(welcome_chunks())
    frames = [item async for item in stream]

    assert frames == [f"data: {WELCOME_MESSAGE}\n\n", "data: [DONE]\n\n"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_bronnen_keep_the_marker_numbers_the_answer_cites():
    sources = [
        {"n": 3, "title": "Derde", "url": "/algoritmekader/drie"},
        {"n": 5, "title": "Vijfde", "url": "/algoritmekader/vijf"},
    ]
    frames = await _collect(_gen("Zie [3] en [5].", f"[SOURCES]{json.dumps(sources)}"))

    bronnen = _decode(frames[-2])
    assert "- **[3]** [Derde](/algoritmekader/drie)" in bronnen
    assert "- **[5]** [Vijfde](/algoritmekader/vijf)" in bronnen


@pytest.mark.critical
@pytest.mark.parametrize(
    ("enabled", "client_id", "expected"),
    [
        ("True", "test-client", True),
        ("False", "test-client", False),
        ("True", "", False),
        ("True", "__SET_ME__", False),
    ],
)
def test_config_reports_whether_the_assistant_can_answer(monkeypatch, enabled, client_id, expected):
    """De widget wordt alleen gemount als deze vlag waar is. Zegt hij ja terwijl
    de poort 503 geeft, dan toont een host een assistent die niets kan."""
    monkeypatch.setenv("ENABLE_CHATBOT", enabled)
    monkeypatch.setenv("BIGO_CLIENT_ID", client_id)
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)

    assert client.get("/ida/api/config/").json()["assistant_available"] is expected

    if not expected:
        # Dezelfde stand moet ook de dichte deur opleveren; anders belooft de
        # config iets anders dan de route doet.
        gated = client.post("/ida/api/messages/stream", json={"content": "hoi"})
        assert gated.status_code == 503


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_source_without_a_url_is_still_listed():
    """Ze weglaten liet het antwoord naar een [n] wijzen die in de bronnenlijst
    ontbrak. Geldt niet langer alleen voor begrippen -- die hebben nu een url --
    maar voor elke chunk waarvan het path nog niet is bijgewerkt.
    """
    sources = [
        {"n": 1, "title": "Transparantie", "url": "/nl/algoritmekader/transparantie"},
        {"n": 2, "title": "gebruiksverantwoordelijke", "url": None},
    ]
    frames = await _collect(_gen("antwoord", f"[SOURCES]{json.dumps(sources)}"))

    assert _decode(frames[-2]) == (
        "\n\n**Bronnen:**\n"
        "- **[1]** [Transparantie](/nl/algoritmekader/transparantie)\n"
        "- **[2]** gebruiksverantwoordelijke"
    )


@pytest.mark.critical
@pytest.mark.anyio
async def test_source_kinds_from_every_source_type_are_labelled():
    sources = [
        {"n": 1, "title": "Parkeercontrole", "url": "/nl/algoritme/L1", "kind": "publication"},
        {"n": 2, "title": "Belastingdienst", "url": "/nl/organisatie/bd", "kind": "organisation"},
        {"n": 3, "title": "eDiensten (Centric)", "url": "/nl/sjablonen", "kind": "sjabloon"},
        {"n": 4, "title": "Over", "url": "/nl/footer/over", "kind": "ar_content"},
        {
            "n": 5,
            "title": "Awb",
            "url": "/nl/algoritmekader/woordenlijst#awb-87",
            "kind": "ak_glossary",
        },
        {
            "n": 6,
            "title": "Transparantie",
            "url": "/nl/algoritmekader/t",
            "kind": "ak_page",
            "page_type": "VEREISTE",
        },
    ]
    frames = await _collect(_gen("antwoord", f"[SOURCES]{json.dumps(sources)}"))
    bronnen = _decode(frames[-2])
    for label in (
        "· algoritme",
        "· organisatie",
        "· sjabloon",
        "· pagina",
        "· begrip",
        "· vereiste",
    ):
        assert label in bronnen


@pytest.mark.critical
def test_welcome_names_the_whole_site():
    from app.services.rag.ida_bridge import WELCOME_MESSAGE

    assert "Algoritmeregister" in WELCOME_MESSAGE and "Algoritmekader" in WELCOME_MESSAGE
    # Eerste contact: de bezoeker hoort te weten dat hij met AI praat
    # (AI-verordening art. 50).
    assert "AI-assistent" in WELCOME_MESSAGE
    # Dat het fouten kan maken staat permanent onder het invoerveld, niet hier:
    # in de begroeting herhalen kostte de eerste regel die iemand leest. Let op de
    # koppeling -- een host die showDisclaimer niet aanzet, mist die zin dan
    # helemaal (zie the internal design notes, bevinding 5).
    assert "kan fouten maken" not in WELCOME_MESSAGE


@pytest.mark.critical
@pytest.mark.anyio
async def test_quick_replies_become_the_widgets_exact_wire_format():
    replies = [{"title": "Vervolgvraag?", "payload": "Vervolgvraag?"}]
    frames = await _collect(_gen("antwoord", f"[QUICK_REPLIES]{json.dumps(replies)}"))
    assert _decode(frames[-2]) == f"[QUICK_REPLIES:{json.dumps(replies)}]"


@pytest.mark.critical
@pytest.mark.anyio
async def test_quick_replies_flush_the_pending_text_buffer_first():
    replies = [{"title": "Vervolgvraag?", "payload": "Vervolgvraag?"}]
    frames = await _collect(_gen("ant", "woord", f"[QUICK_REPLIES]{json.dumps(replies)}"))
    assert _decode(frames[-3]) == "antwoord"
    assert _decode(frames[-2]) == f"[QUICK_REPLIES:{json.dumps(replies)}]"


@pytest.mark.critical
@pytest.mark.anyio
async def test_an_empty_quick_replies_list_produces_no_frame():
    # Same defensive convention as the SOURCES branch: chat.py never sends an
    # empty list, but this branch does not assume its caller got that right.
    frames = await _collect(_gen("antwoord", f"[QUICK_REPLIES]{json.dumps([])}"))
    assert not any("QUICK_REPLIES" in _decode(f) for f in frames)


async def _link(*chunks: str) -> list[str]:
    linked: AsyncIterator[str] = link_citations(_gen(*chunks))
    return [item async for item in linked]


def _markers(*sources: dict) -> str:
    return f"[MARKERS]{json.dumps(list(sources))}"


_EERSTE = {"n": 1, "title": "Eerste", "url": "/nl/een"}
_VIJFDE = {"n": 5, "title": 'Vijfde "pagina"', "url": "/nl/vijf"}
_EERSTE_ALS_1 = '[1](/nl/een "Bron 1: Eerste")'
_VIJFDE_ALS_2 = "[2](/nl/vijf \"Bron 2: Vijfde 'pagina'\")"


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_citation_becomes_a_link_and_the_markers_frame_is_consumed():
    assert await _link(_markers(_EERSTE), "Zie [1] hier.") == [f"Zie {_EERSTE_ALS_1} hier."]


@pytest.mark.critical
@pytest.mark.anyio
async def test_citations_are_numbered_by_first_mention_and_the_sources_follow():
    out = await _link(
        _markers(_EERSTE, _VIJFDE),
        "Eerst [5], dan [1].",
        f"[SOURCES]{json.dumps([_EERSTE, _VIJFDE])}",
    )

    assert (
        out[0]
        == 'Eerst [1](/nl/vijf "Bron 1: Vijfde \'pagina\'"), dan [2](/nl/een "Bron 2: Eerste").'
    )
    sources = json.loads(out[1].removeprefix("[SOURCES]"))
    assert [(s["n"], s["title"]) for s in sources] == [(1, 'Vijfde "pagina"'), (2, "Eerste")]


@pytest.mark.critical
@pytest.mark.anyio
async def test_gelijknamige_algoritmes_are_told_apart_by_their_organisation():
    source = {"n": 1, "title": "Anonimiseren", "url": "/nl/a", "kind": "publication"}
    source["organisation"] = "Gemeente Best"

    linked = await _link(_markers(source), "Zie [1].")
    frames = await _collect(_gen("antwoord", f"[SOURCES]{json.dumps([source])}"))

    assert linked == ['Zie [1](/nl/a "Bron 1: Anonimiseren — Gemeente Best").']
    assert "[Anonimiseren](/nl/a) — Gemeente Best · algoritme" in _decode(frames[-2])


@pytest.mark.critical
@pytest.mark.anyio
@pytest.mark.parametrize("title", ["Eerste\n\n`<meta>`", "Eerste\\"])
async def test_a_title_cannot_break_out_of_the_link(title):
    """A blank line or a trailing backslash made the link invalid, so the
    title was parsed as markdown."""
    source = {"n": 1, "title": title, "url": "/nl/een"}

    (linked,) = await _link(_markers(source), "Zie [1].")

    assert re.fullmatch(r'Zie \[1\]\(/nl/een "Bron 1: [^"\n\\]*"\)\.', linked)


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_citation_split_across_chunks_is_linked_once_it_closes():
    out = await _link(_markers(_EERSTE, _VIJFDE), "privacy.[1][", "5] en [1, 5].")

    assert "".join(out) == (
        f"privacy.{_EERSTE_ALS_1}{_VIJFDE_ALS_2} en {_EERSTE_ALS_1}{_VIJFDE_ALS_2}."
    )


@pytest.mark.critical
@pytest.mark.anyio
async def test_numbers_that_are_no_marker_or_follow_a_word_stay_as_written():
    """[2020] is geen bron, en "Zaken[1]" telt filter_cited ook niet -- ook niet
    als het woord en de haak in twee chunks binnenkomen."""
    out = await _link(_markers(_EERSTE), "In [2020] volgens Zaken", "[1].")

    assert "".join(out) == "In [2020] volgens Zaken[1]."


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_source_without_a_url_keeps_a_plain_number():
    begrip = {"n": 3, "title": "Begrip", "url": None}

    assert await _link(_markers(begrip), "Zie [3].") == ["Zie [1]."]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_control_frame_flushes_held_text_first():
    replies = "[QUICK_REPLIES][]"

    out = await _link(_markers(_EERSTE), "Zie [", replies)

    assert "".join(out[:-1]) == "Zie ["
    assert out[-1] == replies


@pytest.mark.critical
@pytest.mark.anyio
async def test_without_markers_the_stream_passes_through_untouched():
    chunks = ["Hallo [1]", '[QUICK_REPLIES][{"title": "x"}]']

    assert await _link(*chunks) == chunks


@pytest.mark.critical
def test_a_stored_answer_goes_back_to_the_model_without_its_bronnen_and_links():
    stored = (
        'Een IAMA toetst impact [1](/nl/iama "Bron 1: IAMA").'
        "\n\n**Bronnen:**\n- **[1]** [IAMA](/nl/iama) · hulpmiddel"
    )

    assert answer_for_history(stored) == "Een IAMA toetst impact."


@pytest.mark.critical
def test_citation_numbers_do_not_survive_into_the_next_turn():
    """Een [1] uit een vorige beurt is daar bron 1; in de volgende beurt is bron 1
    een ander algoritme, en de widget linkte het overgenomen nummer daarheen."""
    stored = 'Zie [1] en [2, 3]. Zaken[4] blijft tekst. Ook [5](/nl/x "Bron 5: x") weg.'

    assert answer_for_history(stored) == "Zie en. Zaken[4] blijft tekst. Ook weg."


@pytest.mark.critical
@pytest.mark.parametrize("attack", ["[1](", "[1](x", '[1](x "', "[1]"])
def test_a_long_stored_answer_is_cleaned_in_linear_time(attack):
    """De validatie draait op de event loop, voor de rate limit. Een
    kwadratische regex op 1 MB hield de pod een half uur bezig."""
    start = time.perf_counter()
    answer_for_history(attack * (1_000_000 // len(attack)))
    assert time.perf_counter() - start < 1


def test_history_for_prompt_strips_what_the_widget_added():
    turns = [
        {"role": "user", "content": "Wat doet ChatAmsterdam?"},
        {
            "role": "assistant",
            "content": 'Het helpt medewerkers [1](/nl/algoritme/1 "Bron 1: X").'
            "\n\n**Bronnen:**\n- **[1]** [X](/nl/algoritme/1) · algoritme",
        },
    ]
    assert history_for_prompt(turns) == [
        {"role": "user", "content": "Wat doet ChatAmsterdam?"},
        {"role": "assistant", "content": "Het helpt medewerkers."},
    ]


def test_history_for_prompt_leaves_user_turns_untouched():
    turns = [{"role": "user", "content": "En [1] dan?"}]
    assert history_for_prompt(turns) == turns


@pytest.mark.critical
def test_the_streaming_post_answers_without_a_conversation(monkeypatch):
    """Vraag en antwoord in één request, zonder gesprek en zonder cookie. De
    route krijgt geen db-sessie: de override gooit, zodat iemand die hier later
    Depends(get_db) aan hangt de test omver haalt. Ophalen leest zelf nog wel uit
    Postgres via SessionLocal -- wat hier verdwijnt is het opslaan, niet het
    lezen van de index."""
    monkeypatch.setenv("ENABLE_CHATBOT", "True")
    monkeypatch.setenv("BIGO_CLIENT_ID", "test-client")
    from fastapi.testclient import TestClient

    from app.main import app
    from app.middleware.middleware import get_db
    from app.public_rate_limiter import public_limiter
    from app.routers.public import ida

    seen: dict = {}

    async def fake_stream(message, history, **kwargs):
        seen["message"] = message
        seen["history"] = history
        yield "Antwoord."

    monkeypatch.setattr(ida, "stream_answer", fake_stream)

    def _no_database():
        raise AssertionError("deze route hoort de database niet te raken")

    app.dependency_overrides[get_db] = _no_database
    public_limiter.reset()
    try:
        response = TestClient(app).post(
            "/ida/api/messages/stream",
            json={
                "content": "En nu?",
                "history": [
                    {
                        "role": "assistant",
                        "content": "Eerder gezegd. [1]\n\n**Bronnen:**\n- **[1]** [X](/x)",
                    }
                ],
            },
        )
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert seen["message"] == "En nu?"
    # De bronnenlijst en het [n]-nummer van de vorige beurt zijn eruit.
    assert seen["history"] == [{"role": "assistant", "content": "Eerder gezegd."}]
    assert "data: Antwoord." in response.text
    assert response.text.endswith("data: [DONE]\n\n")
    # Het eerste frame gaat vóór de planner over de lijn. Zonder dat houdt een
    # proxy de headers vast tot de eerste antwoorddelta, en blijft de vraag
    # zolang in het invoerveld van de widget staan.
    assert response.text.startswith(": \n\n")


@pytest.mark.critical
def test_history_limits_apply_to_the_answer_not_to_its_links_and_bronnen():
    from app.schemas.ida import IdaStreamRequest

    link = ' [1](/nl/algoritme/abc "Bron 1: Een lange titel — Een gemeente")'
    bronnen = "\n\n**Bronnen:**\n" + "- **[1]** [Een lange titel](/nl/algoritme/abc)\n" * 40
    answer = ("Een zin met bron." + link) * 120 + bronnen
    assert len(answer) > 10_000

    body = IdaStreamRequest(
        content="En nu?",
        history=[{"role": "user", "content": "Vraag?"}, {"role": "assistant", "content": answer}]
        * 3,
    )

    assert body.history[1].content == "Een zin met bron." * 120


def test_the_config_carries_the_welcome_message():
    """De widget rendert de begroeting zelf; er is geen gesprek meer om hem
    doorheen te streamen."""
    from fastapi.testclient import TestClient

    from app.main import app

    body = TestClient(app).get("/ida/api/config/").json()
    assert body["welcome_message"] == WELCOME_MESSAGE


def test_the_config_says_which_version_and_model_answer(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setenv("APP_VERSION", "1.1.224")
    monkeypatch.setenv("LLM_MODEL", "gemma-4-26b-charlotte")
    body = TestClient(app).get("/ida/api/config/").json()
    assert (body["version"], body["model"]) == ("1.1.224", "gemma-4-26b-charlotte")


# --- De vier gevallen die een lezer van deze stream moet aankunnen. -----------
#
# De lezer zelf staat in ida-app en kan hier niet draaien. Wat hier wel kan is
# het contract vastleggen: dit is de referentie-implementatie van de regel uit
# the internal design notes, en de vier gevallen eronder zijn de gevallen
# die wij aanleveren zodra `frontend/` een unittest-runner heeft.


def _read_sse(byte_chunks: list[bytes]) -> str:
    """Leest de stream zoals een `fetch`-lezer dat moet doen: incrementeel
    decoderen, bufferen over leesgrenzen, en alle `data: `-regels van één event
    met een newline aan elkaar plakken."""
    decoder = codecs.getincrementaldecoder("utf-8")()
    buffer = ""
    text = ""
    for chunk in byte_chunks:
        buffer += decoder.decode(chunk)
        while "\n\n" in buffer:
            event, buffer = buffer.split("\n\n", 1)
            payload = "\n".join(line.removeprefix("data: ") for line in event.split("\n"))
            if payload == "[DONE]":
                return text
            text += payload
    raise AssertionError("stream eindigde zonder [DONE]")


def _chop(frames: list[str], size: int) -> list[bytes]:
    raw = "".join(frames).encode()
    return [raw[i : i + size] for i in range(0, len(raw), size)]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_markdown_list_survives_the_round_trip_newlines_and_all():
    answer = "Je hebt nodig:\n\n- een doel\n- een grondslag\n\nDat is het."
    frames = await _collect(_gen(answer))

    assert _read_sse(_chop(frames, 4096)) == answer


@pytest.mark.critical
@pytest.mark.anyio
async def test_the_bronnen_block_survives_the_round_trip():
    sources = [{"n": 1, "title": "Eerste", "url": "/een", "page_type": "VEREISTE"}]
    frames = await _collect(_gen("antwoord", f"[SOURCES]{json.dumps(sources)}"))

    assert _read_sse(_chop(frames, 4096)) == (
        "antwoord\n\n**Bronnen:**\n- **[1]** [Eerste](/een) · vereiste"
    )


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_reader_that_gets_one_byte_at_a_time_still_sees_done():
    answer = "regel 1\nregel 2\n\nregel 3"
    frames = await _collect(_gen(answer))

    # Eén byte per read hakt zowel `[DONE]` als elke eventgrens doormidden.
    assert _read_sse(_chop(frames, 1)) == answer


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_multibyte_character_split_across_two_reads_is_not_mangled():
    answer = "privacyrisico's wegen zwaar — één café, géén twijfel"
    frames = await _collect(_gen(answer))
    raw = "".join(frames).encode()
    assert len(raw) > len("".join(frames)), "test zegt niets zonder meerbyte-tekens"

    for size in range(1, 8):
        assert _read_sse(_chop(frames, size)) == answer


def test_a_huge_history_is_cut_to_the_newest_turns_before_anything_else():
    from app.schemas.ida import IdaStreamRequest

    turns = [{"role": "user", "content": f"beurt {n}"} for n in range(50_000)]

    body = IdaStreamRequest(content="En nu?", history=turns)

    assert [turn.content for turn in body.history] == [f"beurt {n}" for n in range(49_980, 50_000)]
