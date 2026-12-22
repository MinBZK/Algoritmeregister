import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import quote, urlencode

from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.controllers.smart_search import SEARCH_STATEMENT_TIMEOUT_MS
from app.core.settings import Bigo, Rag
from app.crud.ak_search import AkSearchRepository
from app.services.rag.fusion import ChunkHit, rrf_rank, source_key
from app.services.rag.retrieval import content_words, embed_query
from app.utils.logger import get_logger

logger = get_logger(__name__)

_MATCH_START = ""
_MATCH_END = ""
_HEADLINE_OPTIONS = f"StartSel={_MATCH_START}, StopSel={_MATCH_END}, MinWords=25, MaxWords=60"
_SNIPPET_FALLBACK_CHARS = 300
_HEADING_LINE_RE = re.compile(r"^#{1,6}\s*")
_MARKDOWN_EMPHASIS_RE = re.compile(r"\*\*|__|`")
_TAG_LINES = ("Van toepassing op: ", "Bronnen: ")
_HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
_MATCH_RE = re.compile(f"({_MATCH_START}[^{_MATCH_END}]*{_MATCH_END})")

_CORRECTION_THRESHOLD = 0.4


@dataclass(frozen=True)
class SnippetPart:
    text: str
    match: bool


@dataclass(frozen=True)
class AkSearchHit:
    title: str
    path: str
    url: str
    page_type: str | None
    source_type: str
    section: str | None
    snippet: list[SnippetPart]
    extra_matches: int


def _to_hit(row) -> ChunkHit:
    return ChunkHit(
        source_type=row.source_type,
        source_id=row.source_id,
        title=row.title,
        path=row.path,
        page_type=row.page_type,
        field=row.field,
        chunk_index=row.chunk_index,
        content=row.content,
    )


def _plain(line: str) -> str:
    return _MARKDOWN_EMPHASIS_RE.sub("", _HEADING_LINE_RE.sub("", line))


def section_and_text(hit: ChunkHit) -> tuple[str | None, str]:
    if hit.source_type == "ak_glossary":
        return None, _plain(hit.content.partition(": ")[2] or hit.content)
    lines = hit.content.split("\n")[1:]
    section = None
    if hit.field == "body" and lines and _HEADING_LINE_RE.match(lines[0]):
        section = _plain(lines.pop(0)).split(" > ")[-1].strip() or None
    elif hit.field == "summary":
        if lines and lines[0] == hit.page_type:
            lines.pop(0)
        lines = [line for line in lines if not line.startswith(_TAG_LINES)] or lines
    body = " ".join(_plain(line) for line in lines)
    return section, re.sub(r"\s+", " ", body).strip()


class _HeadingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: dict[str, str] = {}
        self._id: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _HEADINGS:
            self._id = dict(attrs).get("id")
            self._text = []

    def handle_endtag(self, tag: str) -> None:
        if tag in _HEADINGS and self._id:
            self.ids.setdefault(_heading_key("".join(self._text)), self._id)
            self._id = None

    def handle_data(self, data: str) -> None:
        if self._id:
            self._text.append(data)


def _heading_key(heading: str) -> str:
    return " ".join(heading.split()).casefold()


def heading_ids(body_html: str) -> dict[str, str]:
    parser = _HeadingParser()
    parser.feed(body_html)
    parser.close()
    return parser.ids


def result_url(path: str, terms: str, anchor: str | None) -> str:
    base, _, own_anchor = path.partition("#")
    query = "?" + urlencode({"zoekterm": terms}, quote_via=quote) if terms else ""
    fragment = anchor or own_anchor
    return base + query + (f"#{fragment}" if fragment else "")


def _section_anchors(
    repo: AkSearchRepository, hits: list[ChunkHit], sections: list[str | None]
) -> list[str | None]:
    page_ids = [
        int(hit.source_id)
        for hit, section in zip(hits, sections, strict=True)
        if hit.source_type == "ak_page" and section
    ]
    if not page_ids:
        return [None] * len(hits)
    ids = {
        str(page_id): heading_ids(html) for page_id, html in repo.published_html(page_ids).items()
    }
    return [
        ids.get(hit.source_id, {}).get(_heading_key(section))
        if hit.source_type == "ak_page" and section
        else None
        for hit, section in zip(hits, sections, strict=True)
    ]


def split_headline(headline: str) -> list[SnippetPart]:
    return [
        SnippetPart(piece[1:-1], True)
        if piece.startswith(_MATCH_START)
        else SnippetPart(piece, False)
        for piece in _MATCH_RE.split(headline)
        if piece
    ]


def excerpt(headline: str, body: str) -> list[SnippetPart]:
    parts = split_headline(headline)
    shown = "".join(part.text for part in parts).strip()
    if shown and not body.startswith(shown):
        parts.insert(0, SnippetPart("… ", False))
    if shown and not body.endswith(shown):
        parts.append(SnippetPart(" …", False))
    return parts


def plain_snippet(body: str) -> list[SnippetPart]:
    if len(body) <= _SNIPPET_FALLBACK_CHARS:
        return [SnippetPart(body, False)]
    return [SnippetPart(body[:_SNIPPET_FALLBACK_CHARS].rsplit(" ", 1)[0] + " …", False)]


def readable_words(stems: list[str], forms: list[tuple[str, str]]) -> list[str]:
    words: dict[str, list[str]] = {}
    for stem, word in forms:
        words.setdefault(stem, []).append(word)
    return [
        min(words[stem], key=lambda w: (len(w), w)) if stem in words else stem for stem in stems
    ]


def _search_sync(
    session: Session, terms: str, vector: list[float] | None, limit: int
) -> list[AkSearchHit]:
    repo = AkSearchRepository(session)
    repo.limit_statement_time(SEARCH_STATEMENT_TIMEOUT_MS)
    text_rows = repo.text_matches(terms, limit) if terms else []
    corrected = False
    if terms and not text_rows:
        terms = " ".join(repo.corrected_terms(terms.split(), _CORRECTION_THRESHOLD))
        corrected = bool(terms)
        text_rows = repo.text_matches(terms, limit) if terms else []
    vector_rows = (
        repo.vector_matches(vector, Rag().max_distance, limit) if vector is not None else []
    )
    text_hits = [_to_hit(row) for row in text_rows]
    extra = {
        source_key(hit): row.matches_on_page - 1
        for hit, row in zip(text_hits, text_rows, strict=True)
    }
    hits = rrf_rank([text_hits, [_to_hit(row) for row in vector_rows]], key=source_key)[:limit]

    sections = [section_and_text(hit)[0] for hit in hits]
    bodies = [section_and_text(hit)[1] for hit in hits]
    if terms and bodies:
        headlines = repo.headlines(terms, bodies, _HEADLINE_OPTIONS)
        snippets = [
            excerpt(headline, body) for headline, body in zip(headlines, bodies, strict=True)
        ]
    else:
        snippets = [plain_snippet(body) for body in bodies]
    anchors = _section_anchors(repo, hits, sections)
    words = terms.split()
    if corrected:
        shown = sorted(
            {part.text.lower() for snippet in snippets for part in snippet if part.match}
            | {word.lower() for hit in hits for word in re.findall(r"\w+", hit.title)}
        )
        words = readable_words(words, repo.words_with_stems(words, shown))
    marked = " ".join(repo.searched_words(words)) if terms and hits else ""
    return [
        AkSearchHit(
            title=hit.title,
            path=hit.path or "",
            url=result_url(hit.path or "", marked, anchor),
            page_type=hit.page_type,
            source_type=hit.source_type,
            section=section,
            snippet=snippet,
            extra_matches=extra.get(source_key(hit), 0),
        )
        for hit, snippet, section, anchor in zip(hits, snippets, sections, anchors, strict=True)
    ]


async def _embed_or_none(query: str) -> list[float] | None:
    if not Bigo().bigo_client_id:
        return None
    try:
        return await embed_query(query)
    except Exception:
        logger.warning("AK-zoeken zonder embedding", exc_info=True)
        return None


async def search_ak(
    session: Session, query: str, limit: int = 1000
) -> tuple[list[AkSearchHit], bool]:
    vector = await _embed_or_none(query)
    results = await run_in_threadpool(_search_sync, session, content_words(query), vector, limit)
    return results, vector is not None
