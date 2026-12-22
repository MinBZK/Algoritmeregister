"""Bronlinks naar de geciteerde passage op de pagina van de bron.

Bewust geen ``#:~:text=``: de browser haalt dat uit de url voordat een script
het ziet, dus de pagina kan er geen balk, focus of melding aan hangen.
"""

import logging
import re
from html.parser import HTMLParser
from typing import NamedTuple
from urllib.parse import quote, urlencode

from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app import models
from app.controllers.templates import get_template_by_id
from app.db.database import SessionLocal
from app.domain.enums import Language
from app.services.rag.fusion import ChunkHit, source_key
from app.services.rag.indexer import load_published_version
from app.services.rag.paths import SJABLONEN_PATH, ar_content_shown_on_path
from app.services.rag.sources import PUBLICATION_FIELDS
from app.utils.config_load import collect_structure_data, get_ttl_hash

logger = logging.getLogger(__name__)

# Moet gelijk blijven aan frontend/app/composables/useSourcePassage.ts.
_BLOCKS = frozenset(
    [
        "p",
        "li",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "td",
        "th",
        "dt",
        "dd",
        "blockquote",
        "pre",
        "figcaption",
        "caption",
    ]
)
_HEADINGS = frozenset(["h1", "h2", "h3", "h4", "h5", "h6"])
_LINE_MARKUP_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+|>\s*)")
_INLINE_MARKUP_RE = re.compile(r"[*_`]+")
_START_WORDS = (6, 10, 16)
_END_WORDS = 6
_MIN_WORDS = 3


class Block(NamedTuple):
    section: str | None
    text: str


class Passage(NamedTuple):
    section: str | None
    start: str
    end: str


def _normal(text: str) -> str:
    return " ".join(text.split())


class _BlockParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[Block] = []
        self._section: str | None = None
        self._text: list[str] = []

    def _flush(self) -> None:
        text = _normal("".join(self._text))
        if text:
            self.blocks.append(Block(self._section, text))
        self._text = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in _BLOCKS:
            return
        self._flush()
        heading_id = dict(attrs).get("id") if tag in _HEADINGS else None
        if heading_id:
            self._section = heading_id

    def handle_endtag(self, tag: str) -> None:
        if tag in _BLOCKS:
            self._flush()

    def handle_data(self, data: str) -> None:
        self._text.append(data)

    def close(self) -> None:
        super().close()
        self._flush()


def page_blocks(body_html: str) -> list[Block]:
    parser = _BlockParser()
    parser.feed(body_html)
    parser.close()
    return parser.blocks


def _candidate_lines(content: str, title: str) -> list[list[str]]:
    lines = content.split("\n")
    # De titel staat in de <h1> van de pagina, niet in body_html.
    if lines and lines[0].strip() == title.strip():
        lines = lines[1:]
    candidates = []
    for line in lines:
        # Een tabelrij valt op de pagina uiteen over cellen.
        if line.lstrip().startswith("#") or "|" in line:
            continue
        words = _INLINE_MARKUP_RE.sub("", _LINE_MARKUP_RE.sub("", line)).split()
        if len(words) >= _MIN_WORDS:
            candidates.append(words)
    return candidates


def _find(phrase: str, blocks: list[str], start: int = 0) -> int:
    needle = f" {phrase} "
    for index in range(start, len(blocks)):
        if needle in f" {blocks[index]} ":
            return index
    return -1


def _occurrences(phrase: str, blocks: list[str]) -> int:
    needle = f" {phrase} "
    return sum(f" {block} ".count(needle) for block in blocks)


def _locate_start(candidates: list[list[str]], texts: list[str]) -> tuple[int, int, str] | None:
    for line, words in enumerate(candidates):
        found: tuple[int, int, str] | None = None
        for size in _START_WORDS:
            phrase = " ".join(words[:size])
            block = _find(phrase.lower(), texts)
            if block < 0:
                break
            found = (line, block, phrase)
            # De pagina markeert de eerste plek waar de woorden staan.
            if _occurrences(phrase.lower(), texts) == 1 or size >= len(words):
                break
        if found:
            return found
    return None


def locate(content: str, title: str, blocks: list[Block]) -> Passage | None:
    candidates = _candidate_lines(content, title)
    texts = [block.text.lower() for block in blocks]
    start = _locate_start(candidates, texts)
    if start is None:
        return None
    first_line, first_block, start_phrase = start
    for words in reversed(candidates[first_line:]):
        end_phrase = " ".join(words[-_END_WORDS:])
        if _find(end_phrase.lower(), texts, first_block) >= 0:
            return Passage(blocks[first_block].section, start_phrase, end_phrase)
    return Passage(blocks[first_block].section, start_phrase, start_phrase)


def passage_url(path: str, passage: Passage) -> str:
    # quote, niet quote_plus: een + blijft in een markdown-link een +.
    query = urlencode({"bron_van": passage.start, "bron_tot": passage.end}, quote_via=quote)
    base, _, anchor = path.partition("#")
    section = passage.section or anchor
    return f"{base}?{query}" + (f"#{section}" if section else "")


class _Page(NamedTuple):
    html: str
    # Voor een kaderpagina haalt locate de sectie uit haar koppen; bij de andere bronnen
    # bepaalt de pagina met de hash wat er openklapt: een tabblad, een vraag, een begrip.
    section: str | None
    # Een sjabloon linkt naar zijn eigen pagina in plaats van naar het overzicht.
    path: str | None = None
    # Een record of kaart van een algoritme staat zo niet op de pagina; dan is het
    # gekozen veld zelf de passage.
    cited: str | None = None


_FAQ_FIELD_RE = re.compile(r"(?:question|answer)(\d+)")
_TEMPLATE_STANDARD = "1.0"


def _tab_of(standard_version: str | None, field: str) -> str | None:
    _, layouts = collect_structure_data(get_ttl_hash())
    layout = layouts.get(standard_version or "")
    # De korte beschrijving staat in de kaart boven de tabbladen, niet in een tabblad.
    if layout is None or field == layout.genericCardGrouping.mainElement:
        return None
    return next((tab.key for tab in layout.tabsGrouping if field in tab.rows), None)


# ponytail: trefwoorden per veld; een vraag die een veld anders verwoordt, krijgt het
# doel. Een betere keuze vraagt het veld van de planner.
_FIELD_WORDS = {
    "goal": ("doel", "waarvoor", "waarom", "bedoeld"),
    "impact": ("impact", "gevolg", "effect"),
    "proportionality": ("afweging", "proportional", "evenredig"),
    "decision_making_process": ("besluit", "beslis"),
    "lawful_basis": ("wet", "grondslag", "juridisch", "rechtsgrond"),
    "source_data": ("gegeven", "data", "bron"),
    "methods_and_models": ("methode", "model", "werkt", "werking", "techniek"),
    "human_intervention": ("menselijk", "mens ", "tussenkomst", "toezicht"),
    "risks": ("risico",),
    "impacttoetsen": ("impacttoets", "toets"),
    "iama_description": ("iama",),
    "dpia_description": ("dpia",),
}


def _asked_field(version, question: str) -> str | None:
    question = f" {question.lower()} "
    filled = [
        f
        for f in PUBLICATION_FIELDS
        if isinstance(getattr(version, f, None), str) and getattr(version, f).strip()
    ]
    scored = [(sum(w in question for w in _FIELD_WORDS.get(f, ())), f) for f in filled]
    best = max(scored, default=(0, None))
    if best[0]:
        return best[1]
    return next((f for f in ("goal", "description_short") if f in filled), None)


def _faq_anchor(field: str) -> str | None:
    match = _FAQ_FIELD_RE.fullmatch(field)
    return f"question{match.group(1)}" if match else None


def _ak_pages(session, hits: list[ChunkHit]) -> dict[int, str]:
    page_ids = [int(hit.source_id) for hit in hits if hit.source_type == "ak_page"]
    rows = session.execute(
        select(models.AkPage.id, models.AkPageRevision.body_html)
        .join(
            models.AkPageRevision,
            models.AkPage.published_revision_id == models.AkPageRevision.id,
        )
        .where(models.AkPage.id.in_(page_ids))
    )
    return {page_id: html for page_id, html in rows.tuples().all() if html}


def _ar_content_body(session, group_key: str, field_key: str) -> str | None:
    return session.scalar(
        select(models.ArContentRevision.body)
        .join(
            models.ArContentField,
            models.ArContentField.published_revision_id == models.ArContentRevision.id,
        )
        .join(models.ArContentGroup, models.ArContentField.group_id == models.ArContentGroup.id)
        .where(
            models.ArContentGroup.group_key == group_key,
            models.ArContentField.field_key == field_key,
            models.ArContentField.language == "nl",
        )
    )


def _field_page(value, section: str | None, path: str | None = None) -> _Page | None:
    return _Page(value, section, path) if isinstance(value, str) and value.strip() else None


def _publication_page(session, hit: ChunkHit, question: str) -> _Page | None:
    version = load_published_version(session, hit.source_id)
    if version is None:
        return None
    if hit.field in PUBLICATION_FIELDS:
        tab = _tab_of(version.standard_version, hit.field)
        return _field_page(getattr(version, hit.field, None), tab)
    field = _asked_field(version, question)
    page = _field_page(getattr(version, field, None) if field else None, None)
    if page is None or field is None:
        return None
    cited = "\n".join(block.text for block in page_blocks(page.html))
    return page._replace(section=_tab_of(version.standard_version, field), cited=cited)


def _page_of(session, hit: ChunkHit, ak_html: dict[int, str], question: str) -> _Page | None:
    """Wat de pagina van deze bron toont, of None als de passage er niet op staat."""
    kind = hit.source_type
    if kind == "ak_page":
        return _field_page(ak_html.get(int(hit.source_id)), None)
    if kind == "publication":
        return _publication_page(session, hit, question)
    if kind == "sjabloon":
        template = get_template_by_id(_TEMPLATE_STANDARD, hit.source_id, Language.NLD)
        if template is None:
            return None
        tab = _tab_of(_TEMPLATE_STANDARD, hit.field)
        path = f"{SJABLONEN_PATH}/{hit.source_id}"
        return _field_page(getattr(template, hit.field, None), tab, path)
    if kind == "ak_glossary":
        term = session.get(models.AkGlossaryTerm, int(hit.source_id))
        anchor = (hit.path or "").partition("#")[2] or None
        return _field_page(term.definition if term else None, anchor)
    if kind == "ar_content" and ar_content_shown_on_path(hit.source_id):
        body = _ar_content_body(session, hit.source_id, hit.field)
        return _field_page(body, _faq_anchor(hit.field))
    # Een organisatie is als samengestelde zin geïndexeerd, die niet op haar pagina staat.
    return None


def _published(hits: list[ChunkHit], question: str) -> dict[str, _Page]:
    with SessionLocal() as session:
        ak_html = _ak_pages(session, hits)
        pages = {source_key(hit): _page_of(session, hit, ak_html, question) for hit in hits}
    return {key: page for key, page in pages.items() if page}


def _cited_text(hit: ChunkHit) -> str:
    # Een begrip is als "term: definitie" geïndexeerd; op de pagina staan die apart.
    return hit.content.partition(": ")[2] if hit.source_type == "ak_glossary" else hit.content


def _url_for(hit: ChunkHit, page: _Page | None) -> str | None:
    if page is None or not hit.path:
        return None
    passage = locate(page.cited or _cited_text(hit), hit.title, page_blocks(page.html))
    if passage is None:
        return None
    if hit.source_type != "ak_page":
        passage = passage._replace(section=page.section)
    return passage_url(page.path or hit.path, passage)


async def passage_urls(hits: list[ChunkHit], question: str = "") -> dict[str, str]:
    """De eerste hit per bron, dezelfde die build_sources als bron neemt."""
    best: dict[str, ChunkHit] = {}
    for hit in hits:
        if hit.path:
            best.setdefault(source_key(hit), hit)
    if not best:
        return {}
    try:
        pages = await run_in_threadpool(_published, list(best.values()), question)
    except Exception:
        # Zonder passage opent de link de pagina; het antwoord gaat gewoon door.
        logger.warning("Bronpassages niet op te halen", exc_info=True)
        return {}
    urls = {}
    for key, hit in best.items():
        url = _url_for(hit, pages.get(key))
        if url is not None:
            urls[key] = url
    return urls
