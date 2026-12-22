"""Turns app.services.rag.chat.stream_answer's chunks into IDA's SSE wire
format: sources become a markdown list, deltas are coalesced, and the stream
is terminated with [DONE].
"""

import json
import re
from collections.abc import AsyncIterator

from app.services.rag.chat import BUSY_MESSAGE
from app.utils.html import escape_markdown

# "Kan fouten maken" staat permanent onder het invoerveld (widget showDisclaimer);
# het hier herhalen kostte de eerste regel die de bezoeker leest. Wat blijft is de
# AI-melding zelf, die de AI-verordening art. 50 vraagt.
WELCOME_MESSAGE = (
    "Hallo! Ik ben de AI-assistent van het Algoritmeregister en het Algoritmekader. Ik antwoord "
    "op basis van wat daar gepubliceerd is. Vraag me naar een algoritme, een organisatie, een "
    "begrip of een vereiste uit het kader."
)

_STATUS_PREFIX = "[STATUS]"
_SOURCES_PREFIX = "[SOURCES]"
_QUICK_REPLIES_PREFIX = "[QUICK_REPLIES]"
_MARKERS_PREFIX = "[MARKERS]"
_CONTROL_PREFIXES = (_STATUS_PREFIX, _SOURCES_PREFIX, _QUICK_REPLIES_PREFIX)
_CITATION_RE = re.compile(r"(?<!\w)\[(\d+(?:\s*,\s*\d+)*)\](?!\()")
_OPEN_CITATION_RE = re.compile(r"\[[\d\s,]*$")


async def link_citations(chunks: AsyncIterator[str]) -> AsyncIterator[str]:
    """Maakt van elke [n] een link naar zijn bron zodra het nummer binnen is,
    doorgenummerd op volgorde van eerste vermelding. Zonder dit bleef [n] kale
    tekst tot de bronnenlijst aan het eind van de stream binnenkwam."""
    targets: dict[int, dict] = {}
    numbers: dict[int, int] = {}
    pending = ""
    last = ""

    def rewrite(text: str) -> str:
        nonlocal last
        # Het teken voor de chunk telt mee voor (?<!\w): "Zaken" + "[1]" is geen
        # verwijzing, net zoals filter_cited hem op het hele antwoord niet telt.
        linked = _CITATION_RE.sub(
            lambda match: _link_citation(match, targets, numbers), last + text
        )[len(last) :]
        last = text[-1:]
        return linked

    async for chunk in chunks:
        if chunk.startswith(_MARKERS_PREFIX):
            targets = {s["n"]: s for s in json.loads(chunk[len(_MARKERS_PREFIX) :])}
            continue
        if not targets:
            yield chunk
            continue
        if chunk.startswith(_CONTROL_PREFIXES):
            if pending:
                yield rewrite(pending)
                pending = ""
            yield _renumbered(chunk, numbers)
            continue
        pending += chunk
        cut = _unheld_length(pending)
        if cut:
            yield rewrite(pending[:cut])
            pending = pending[cut:]
    if pending:
        yield rewrite(pending)


def _link_citation(match: re.Match[str], targets: dict[int, dict], numbers: dict[int, int]) -> str:
    cited = [int(n) for n in match.group(1).split(",")]
    if not all(n in targets for n in cited):
        return match.group(0)
    return "".join(
        _citation_link(numbers.setdefault(n, len(numbers) + 1), targets[n]) for n in cited
    )


def _citation_link(number: int, source: dict) -> str:
    if not source.get("url"):
        return f"[{number}]"
    # A blank line or a trailing backslash would break the link and let the title
    # be parsed as markdown.
    title = " ".join(_titled(source).split()).replace('"', "'").replace("\\", "")
    return f'[{number}]({source["url"]} "Bron {number}: {title}")'


def _unheld_length(pending: str) -> int:
    # Een verwijzing kan over twee chunks geknipt zijn ("[1][" + "2]"): hou
    # een open haakje met alleen cijfers erachter vast tot hij sluit.
    held = _OPEN_CITATION_RE.search(pending)
    return held.start() if held else len(pending)


def _renumbered(chunk: str, numbers: dict[int, int]) -> str:
    return _renumber_sources(chunk, numbers) if chunk.startswith(_SOURCES_PREFIX) else chunk


def _renumber_sources(chunk: str, numbers: dict[int, int]) -> str:
    sources = json.loads(chunk[len(_SOURCES_PREFIX) :])
    for source in sources:
        source["n"] = numbers.setdefault(source["n"], len(numbers) + 1)
    return _SOURCES_PREFIX + json.dumps(sorted(sources, key=lambda source: source["n"]))


_SOURCES_HEADING = "\n\n**Bronnen:**"
# Zonder [ in de klasse van de URL kost een reeks "[1](" kwadratische tijd.
_LINKED_CITATION_RE = re.compile(r'\[(\d+)\]\([^)\s\[]*(?: "[^"]*")?\)')
# Ruim boven wat chat.py per beurt doorlaat: de opgemaakte tekst is langer dan wat
# het model krijgt.
_MAX_STORED_ANSWER_CHARS = 50_000
_BARE_CITATION_RE = re.compile(r"\s?(?<!\w)\[\d+(?:\s*,\s*\d+)*\]")


def answer_for_history(content: str) -> str:
    """Een bewaard antwoord zonder wat de widget erbij kreeg. Zag het model zijn
    eerdere antwoorden met bronnenlijst terug in de geschiedenis, dan schreef hij
    er zelf weer een bij, naast die van het systeem. De [n]-nummers gaan er ook
    uit: ze horen bij de bronnen van die beurt, en het model nam ze over in een
    volgend antwoord waar [1] een andere bron was, die de widget dan verkeerd
    linkte."""
    prose = content[:_MAX_STORED_ANSWER_CHARS].split(_SOURCES_HEADING)[0]
    prose = _LINKED_CITATION_RE.sub(r"[\1]", prose)
    return re.sub(r" {2,}", " ", _BARE_CITATION_RE.sub("", prose)).strip()


def history_for_prompt(turns: list[dict]) -> list[dict]:
    """De geschiedenis komt van de browser, niet uit onze database. Wat de widget
    aan een antwoord toevoegde -- de bronnenlijst en de [n]-nummers -- moet er
    hier uit, want anders neemt het model ze over in een volgend antwoord waar
    [1] een andere bron is."""
    return [
        {**turn, "content": answer_for_history(turn["content"])}
        if turn.get("role") == "assistant"
        else turn
        for turn in turns
    ]


async def welcome_chunks() -> AsyncIterator[str]:
    yield WELCOME_MESSAGE


_KINDS = {
    "VEREISTE": "vereiste",
    "MAATREGEL": "maatregel",
    "HULPMIDDEL": "hulpmiddel",
    "publication": "algoritme",
    "organisation": "organisatie",
    "sjabloon": "sjabloon",
    "ar_content": "pagina",
    "ak_glossary": "begrip",
    "dashboard": "dashboard",
}


def _titled(source: dict) -> str:
    organisation = source.get("organisation")
    return f"{source['title']} — {organisation}" if organisation else str(source["title"])


def sources_markdown(raw: str) -> str:
    sources = json.loads(raw[len(_SOURCES_PREFIX) :])
    seen: set[str] = set()
    lines = []
    for source in sorted(sources, key=lambda s: s["n"]):
        url = source.get("url")
        # Een bron zonder url is een chunk waarvan het path nog niet is
        # bijgewerkt. Ze overslaan liet het antwoord naar een [n] verwijzen die
        # nergens in de bronnenlijst stond; ze horen er zonder link in.
        key = url or f"title:{source['title']}"
        if key in seen:
            continue
        seen.add(key)
        # The answer text cites the marker the model was given, which numbers all
        # retrieved sources -- not just the cited ones. Carrying that number into
        # the list keeps "[5]" in the prose pointing at the right entry.
        title = escape_markdown(source["title"])
        entry = f"[{title}]({url})" if url else title
        if source.get("organisation"):
            entry += f" — {escape_markdown(source['organisation'])}"
        # Het soort bron erbij: een vereiste weegt anders dan een hulpmiddel, en
        # dat is aan de titel alleen niet te zien.
        kind = _KINDS.get((source.get("page_type") or "").upper()) or _KINDS.get(
            source.get("kind") or ""
        )
        lines.append(f"- **[{source['n']}]** {entry}{f' · {kind}' if kind else ''}")
    return "\n\n**Bronnen:**\n" + "\n".join(lines) if lines else ""


def _sse_frame(text: str) -> str:
    # EventSource rejoins multiple `data:` lines of one event with `\n`, so a
    # newline inside a delta must become its own `data: ` line or it is lost.
    # SSE also ends a line at a bare CR, so CRLF and CR are normalised first:
    # left in, two CRs would close the event and start a new one.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return f"data: {text.replace(chr(10), chr(10) + 'data: ')}\n\n"


# De widget rendert een streamend bericht bij elke frame opnieuw: markdown-it
# over de hele tekst tot dan toe, gevolgd door een v-html van de complete
# subtree. Ongebufferd zijn dat honderden rondes per antwoord. Gebufferd op een
# paar woorden blijft het werk een orde kleiner terwijl de tekst nog zichtbaar
# aangroeit: het model levert een antwoord in ongeveer een seconde, dus grotere
# frames laten het in één klap verschijnen in plaats van lopen.
_MIN_FRAME_CHARS = 24


async def to_ida_sse(chunks: AsyncIterator[str]) -> AsyncIterator[str]:
    buffer = ""
    busy = False
    async for chunk in chunks:
        if chunk.endswith(BUSY_MESSAGE):
            buffer += chunk.removesuffix(BUSY_MESSAGE)
            busy = True
            continue
        frames, buffer = _frames_for(buffer, chunk)
        for frame in frames:
            yield _sse_frame(frame)
    if buffer:
        yield _sse_frame(buffer)
    # EventSource only closes on an explicit terminator; without this the
    # browser reconnects and the whole answer streams again from the LLM.
    yield "data: [ERROR:busy]\n\n" if busy else "data: [DONE]\n\n"


def _frames_for(buffer: str, chunk: str) -> tuple[list[str], str]:
    """The frames to send for one chunk, and what stays in the buffer."""
    if chunk.startswith(_STATUS_PREFIX):
        return [], buffer
    if chunk.startswith((_SOURCES_PREFIX, _QUICK_REPLIES_PREFIX)):
        control = _control_frame(chunk)
        if not control:
            return [], buffer
        # Bronnen en vervolgvragen zijn een eigen frame, na alles wat nog in de
        # buffer stond, zodat ze niet halverwege een zin aangeplakt worden.
        return [text for text in (buffer, control) if text], ""
    buffer += chunk
    if len(buffer) >= _MIN_FRAME_CHARS:
        return [buffer], ""
    return [], buffer


def _control_frame(chunk: str) -> str:
    if chunk.startswith(_SOURCES_PREFIX):
        return sources_markdown(chunk)
    replies = json.loads(chunk[len(_QUICK_REPLIES_PREFIX) :])
    return f"[QUICK_REPLIES:{json.dumps(replies)}]" if replies else ""
