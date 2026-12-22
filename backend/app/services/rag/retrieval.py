import re

from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.settings import Bigo, Rag
from app.db.database import SessionLocal
from app.infrastructure.llm.bigo_client import get_bigo_client
from app.services.rag.fusion import ChunkHit, cap_per_source, rrf_merge, source_key
from app.utils.logger import get_logger

logger = get_logger(__name__)

_LEG_OVERSAMPLE = 3
_LEG_CHUNKS_PER_SOURCE = 3
_FOLLOW_UP_MAX_CHARS = 60
_FOLLOW_UP_OPENERS = re.compile(
    r"^(en|maar|dus|ook|verder|daarnaast|hoeveel|waarom|wanneer|waar|wie|hoe"
    r"|die|dat|deze|dit|hij|zij|ze|het|daar|hier|toch)\b",
    re.IGNORECASE,
)
# Question and meta words carry no content, and under OR-semantics without IDF
# they outrank a genuinely rare term because they occur on every page.
_STOPWORDS = frozenset(
    [
        "welk",
        "welke",
        "wat",
        "wie",
        "waar",
        "wanneer",
        "waarom",
        "hoe",
        "hoeveel",
        "staat",
        "staan",
        "bevat",
        "bevatten",
        "pagina",
        "document",
        "documenten",
        "term",
        "woord",
        "tekst",
        "zegt",
        "zeggen",
        "kun",
        "kan",
        "kunt",
        "vind",
        "vinden",
        "uitleg",
        "uitleggen",
        "vraag",
        "graag",
        "noem",
        "geef",
        "toon",
        "laat",
        "zien",
        "betekent",
        "moet",
        "mag",
    ]
)

_COLUMNS = """
    SELECT c.source_type, c.source_id, c.title, c.path,
           c.page_type, c.field, c.chunk_index, c.content, e.organisation_name AS organisation
"""

_ORGANISATION = """
    LEFT JOIN rag_entity e ON e.entity_type = c.source_type AND e.entity_id = c.source_id
"""

# AK chunks must come from the revision that is currently published; every
# other source is replaced wholesale on write and is therefore always current.
_FRESHNESS = """
    LEFT JOIN ak_page p ON c.source_type = 'ak_page' AND p.id::text = c.source_id
    WHERE (
        c.source_type <> 'ak_page'
        OR (p.published_revision_id IS NOT NULL AND c.revision_id = p.published_revision_id)
    )
"""

_VECTOR_SQL = text(
    _COLUMNS
    + ", (c.embedding <=> CAST(:query_embedding AS vector)) AS distance FROM rag_chunk c"
    + _ORGANISATION
    + _FRESHNESS
    + """
      AND (c.embedding <=> CAST(:query_embedding AS vector)) <= :max_distance
    ORDER BY c.embedding <=> CAST(:query_embedding AS vector)
    LIMIT :limit
    """
)

# Een gevonden publicatie heeft gemiddeld vier chunks: die zelf ophalen, niet
# achteraf filteren uit de globale top-8, waar haar impacttekst van andere
# publicaties verloor en het model zonder bron weigerde.
_OWN_SQL = text(
    _COLUMNS
    + ", (c.embedding <=> CAST(:query_embedding AS vector)) AS distance FROM rag_chunk c"
    + _ORGANISATION
    + _FRESHNESS
    + """
      AND c.source_type = :source_type AND c.source_id = :source_id
    ORDER BY c.embedding <=> CAST(:query_embedding AS vector)
    """
)

# The tsquery's & operators are rewritten to |: AND-ing every word makes a
# question-shaped query match nothing, while ts_rank_cd still ranks a multi-term
# match above a single-term one. content_tsv is een opgeslagen kolom met de
# titel op gewicht A: rangschikken kost geen ontleding per rij meer, en een
# pagina die de gezochte term in zijn titel draagt wint van een die hem
# terloops noemt.
_TEXT_SQL = text(
    """
    WITH q AS (
        SELECT replace(plainto_tsquery('NLD'::regconfig, :query)::text, '&', '|')::tsquery
               AS or_query
    )
    """
    + _COLUMNS
    + ", (c.embedding <=> CAST(:query_embedding AS vector)) AS distance"
    + " FROM rag_chunk c CROSS JOIN q"
    + _ORGANISATION
    + _FRESHNESS
    + """
      AND c.content_tsv @@ q.or_query
      AND (c.embedding <=> CAST(:query_embedding AS vector)) <= :max_distance
    ORDER BY ts_rank_cd(c.content_tsv, q.or_query) DESC
    LIMIT :limit
    """
)

# Een vraag die een term uit de taxonomie noemt ("duurzaamheid", "handreiking",
# "uitfaseren") vraagt om alles wat daaronder valt, en gelijkenis op inhoud
# vindt dat niet compleet: tien pagina's over duurzaamheid lijken niet alle
# tien op de vraag. De tags van de redactie wel. Alleen voor kleine termen: een
# rol als 'projectleider' hangt aan 151 pagina's en is een filter, geen
# opsomming. Per pagina één chunk, de samenvatting als die er is.
_TAXONOMY_MAX_PAGES = 12
_TAXONOMY_SQL = text(
    """
    WITH term AS (
        SELECT t.id
        FROM ak_taxonomy_term t
        JOIN ak_page_term pt ON pt.term_id = t.id
        JOIN ak_page p ON p.id = pt.page_id AND p.published_revision_id IS NOT NULL
        WHERE regexp_replace(lower(:query), '[-_]', ' ', 'g')
              ~ ('\\m' || regexp_replace(lower(t.label), '[-_]', ' ', 'g') || 's?\\M')
        GROUP BY t.id
        HAVING count(*) <= :max_pages
    )
    """
    + _COLUMNS
    + """
    FROM (
        SELECT DISTINCT ON (c.source_id) c.*
        FROM term
        JOIN ak_page_term pt ON pt.term_id = term.id
        JOIN ak_page p ON p.id = pt.page_id
        JOIN rag_chunk c ON c.source_type = 'ak_page' AND c.source_id = p.id::text
                        AND c.revision_id = p.published_revision_id
        ORDER BY c.source_id, (c.field <> 'summary'), c.chunk_index
    ) c
    """
    + _ORGANISATION
    + """
    ORDER BY c.title
    LIMIT :limit
    """
)


# Hoeveel sjablonen er hoogstens vooraan komen als de vraag erom vraagt: genoeg
# voor een opsomming, weinig genoeg om de rest van de treffers te laten staan.
_TEMPLATE_HITS = 3
_TEMPLATE_RE = re.compile(r"\bsjabl(?:oon|onen)\b", re.I)


def _asks_for_templates(message: str) -> bool:
    return bool(_TEMPLATE_RE.search(message))


def _chunk_key(hit: ChunkHit) -> tuple:
    return (hit.source_type, hit.source_id, hit.field, hit.chunk_index)


def _brief(hit: ChunkHit, legs: str) -> str:
    title = (hit.title or "?")[:10].rstrip()
    score = f"{hit.distance:.2f}".lstrip("0") if hit.distance is not None else "-"
    return f"{legs}{title}\u00b7{hit.field[:1]}{score}"


_DEBUG_PICKS = 4


def debug_line(
    message: str,
    embed_query: str,
    vector_hits: list[ChunkHit],
    text_hits: list[ChunkHit],
    merged: list[ChunkHit],
    taxonomy: int = 0,
) -> str:
    """Een regel per vraag, kort genoeg om in een terminal te passen: wat er in
    ging, wat elke leg opleverde en wat het werd. De band naast de vectorleg is
    waarop max_distance wordt afgesteld. Een '*' betekent dat beide legs de
    chunk vonden -- de overeenstemming waar RRF op rangschikt -- en een '~' dat
    alleen de tekstleg hem had."""
    in_vector = {_chunk_key(hit) for hit in vector_hits}
    in_text = {_chunk_key(hit) for hit in text_hits}

    def legs_of(hit: ChunkHit) -> str:
        key = _chunk_key(hit)
        if key in in_vector and key in in_text:
            return "*"
        return "~" if key in in_text else ""

    distances = [hit.distance for hit in vector_hits if hit.distance is not None]
    band = f"[{min(distances):.2f}-{max(distances):.2f}]".replace("0.", ".") if distances else ""
    context = "+ctx" if embed_query != message else ""
    picks = " ".join(_brief(hit, legs_of(hit)) for hit in merged[:_DEBUG_PICKS])
    rest = f" +{len(merged) - _DEBUG_PICKS}" if len(merged) > _DEBUG_PICKS else ""
    tagged = f" x{taxonomy}" if taxonomy else ""
    return (
        f"{message[:28]!r}{context} v{len(vector_hits)}{band} "
        f"t{len(text_hits)}{tagged} > {picks or '-'}{rest}"
    )


def contextualise_query(message: str, history: list[dict]) -> str:
    stripped = message.strip()
    is_follow_up = len(stripped) <= _FOLLOW_UP_MAX_CHARS or bool(_FOLLOW_UP_OPENERS.match(stripped))
    if not is_follow_up:
        return message
    previous = next(
        (turn["content"] for turn in reversed(history) if turn.get("role") == "user"), None
    )
    return f"{previous}\n{message}" if previous else message


def content_words(query: str) -> str:
    words = re.findall(r"\w+", query, flags=re.UNICODE)
    return " ".join(word for word in words if word.casefold() not in _STOPWORDS)


def _to_hit(row, distance: float | None = None) -> ChunkHit:
    return ChunkHit(
        source_type=row.source_type,
        source_id=row.source_id,
        title=row.title,
        path=row.path,
        page_type=row.page_type,
        field=row.field,
        chunk_index=row.chunk_index,
        content=row.content,
        distance=distance,
        organisation=row.organisation,
    )


def _vector_literal(query_vector: list[float]) -> str:
    return "[" + ", ".join(str(value) for value in query_vector) + "]"


def search_vector(
    session: Session,
    query_vector: list[float],
    limit: int,
    max_distance: float | None = None,
) -> list[ChunkHit]:
    rows = session.execute(
        _VECTOR_SQL,
        {
            "query_embedding": _vector_literal(query_vector),
            "max_distance": Rag().max_distance if max_distance is None else max_distance,
            "limit": limit * _LEG_OVERSAMPLE,
        },
    ).fetchall()
    return cap_per_source(
        [_to_hit(row, row.distance) for row in rows], _LEG_CHUNKS_PER_SOURCE, limit
    )


def own_chunks(
    session: Session, source_type: str, source_id: str, query_vector: list[float]
) -> list[ChunkHit]:
    rows = session.execute(
        _OWN_SQL,
        {
            "query_embedding": _vector_literal(query_vector),
            "source_type": source_type,
            "source_id": source_id,
        },
    ).fetchall()
    return [_to_hit(row, row.distance) for row in rows]


def search_text(
    session: Session,
    query: str,
    query_vector: list[float],
    limit: int,
    max_distance: float | None = None,
) -> list[ChunkHit]:
    """Rangschikt op tekstrelevantie, maar laat alleen chunks door die ook
    semantisch in de buurt liggen. Zonder die grens haalt elk gedeeld woord de
    tekstleg binnen: een vraag over treinen kreeg zo pagina's mee omdat het
    woord 'tijd' erin voorkwam, en het model moest de weigering doen."""
    terms = content_words(query)
    if not terms:
        return []
    rows = session.execute(
        _TEXT_SQL,
        {
            "query": terms,
            "query_embedding": _vector_literal(query_vector),
            "max_distance": Rag().max_distance if max_distance is None else max_distance,
            "limit": limit * _LEG_OVERSAMPLE,
        },
    ).fetchall()
    return cap_per_source(
        [_to_hit(row, row.distance) for row in rows], _LEG_CHUNKS_PER_SOURCE, limit
    )


def search_taxonomy(session: Session, query: str) -> list[ChunkHit]:
    rows = session.execute(
        _TAXONOMY_SQL,
        {"query": query, "max_pages": _TAXONOMY_MAX_PAGES, "limit": _TAXONOMY_MAX_PAGES * 2},
    ).fetchall()
    return [_to_hit(row) for row in rows]


async def embed_query(query: str) -> list[float]:
    vectors = await get_bigo_client().embed(Bigo().embedding_model, [query])
    return vectors[0]


# Hoofdletters, want "dat" en "bio" zijn ook gewone woorden; de AI-verordening is een filter.
_LAW_PREFIXES = {"AVG": "avg", "Awb": "awb", "AWB": "awb", "Woo": "woo", "WOO": "woo", "BIO": "bio"}
_LAW_RE = re.compile(r"\b(" + "|".join(_LAW_PREFIXES) + r")\b")
_LAW_MAX_PAGES = 15
_LAW_SQL = text(
    _COLUMNS
    + """
    FROM (
        SELECT DISTINCT ON (c.source_id) c.*
        FROM ak_page p
        JOIN rag_chunk c ON c.source_type = 'ak_page' AND c.source_id = p.id::text
                        AND c.revision_id = p.published_revision_id
        WHERE p.published_revision_id IS NOT NULL
          AND p.path LIKE '%/vereisten/' || :prefix || '-%'
        ORDER BY c.source_id, (c.field <> 'summary'), c.chunk_index
    ) c
    """
    + _ORGANISATION
    + """
    ORDER BY c.path
    LIMIT :limit
    """
)


def law_prefixes(query: str) -> list[str]:
    return list(dict.fromkeys(_LAW_PREFIXES[name] for name in _LAW_RE.findall(query)))


def search_laws(session: Session, query: str) -> list[ChunkHit]:
    return [
        _to_hit(row)
        for prefix in law_prefixes(query)
        for row in session.execute(_LAW_SQL, {"prefix": prefix, "limit": _LAW_MAX_PAGES}).fetchall()
    ]


def _search_all_sync(
    session: Session,
    embed_text: str,
    vector: list[float],
    candidate_pool: int,
    max_distance: float | None,
) -> tuple[list[ChunkHit], list[ChunkHit], list[ChunkHit]]:
    vector_hits = search_vector(session, vector, candidate_pool, max_distance)
    text_hits = search_text(session, embed_text, vector, candidate_pool, max_distance)
    taxonomy_hits = [*search_taxonomy(session, embed_text), *search_laws(session, embed_text)]
    return vector_hits, text_hits, taxonomy_hits


def _templates_first(
    merged: list[ChunkHit], candidates: list[ChunkHit], top_k: int
) -> list[ChunkHit]:
    # Een vraag die het woord sjabloon noemt kreeg publicaties bovenaan: die
    # dragen hetzelfde onderwerp in hun lopende tekst, terwijl bij een
    # sjabloon het woord alleen als structuurmarkering in de context staat en
    # dus lichter weegt. Een pagina die het woord in een zin gebruikt
    # ("Verbeterd: Sjablonen pagina") won het zo van de sjablonen zelf. Ze
    # stonden er soms wel bij, maar te laag: het model schrijft over wat
    # bovenaan staat, dus aanwezigheid alleen is niet genoeg.
    seen: set[tuple] = set()
    templates: list[ChunkHit] = []
    for hit in candidates:
        if hit.source_type != "sjabloon" or _chunk_key(hit) in seen:
            continue
        seen.add(_chunk_key(hit))
        templates.append(hit)
        if len(templates) == _TEMPLATE_HITS:
            break
    if not templates:
        return merged
    rest = [hit for hit in merged if _chunk_key(hit) not in seen]
    return [*templates, *rest[: top_k - len(templates)]]


def _with_site_page(
    merged: list[ChunkHit], candidates: list[ChunkHit], top_k: int
) -> list[ChunkHit]:
    # Algoritmekader-pagina's over hetzelfde onderwerp duwden de pagina's van de site zelf
    # ("Waarom staat bij het ene algoritme meer informatie?") uit de top-k.
    if any(hit.source_type == "ar_content" for hit in merged):
        return merged
    site = next((hit for hit in candidates if hit.source_type == "ar_content"), None)
    return merged if site is None else [*merged[: top_k - 1], site]


async def retrieve(
    message: str,
    history: list[dict] | None = None,
    max_distance: float | None = None,
    query_vector: list[float] | None = None,
    session: Session | None = None,
) -> list[ChunkHit]:
    """The three searches below are synchronous psycopg2/SQLAlchemy calls, run
    via ``run_in_threadpool`` so a chat turn's DB work doesn't block the event
    loop for every other in-flight request. ``session`` lets a caller that
    already has one open (``routing.route()``) reuse it instead of opening a
    second DB connection per turn.
    """
    settings = Rag()
    embed_text = contextualise_query(message, history or [])
    vector = query_vector if query_vector is not None else await embed_query(embed_text)

    if session is not None:
        vector_hits, text_hits, taxonomy_hits = await run_in_threadpool(
            _search_all_sync, session, embed_text, vector, settings.candidate_pool, max_distance
        )
    else:
        with SessionLocal() as owned_session:
            vector_hits, text_hits, taxonomy_hits = await run_in_threadpool(
                _search_all_sync,
                owned_session,
                embed_text,
                vector,
                settings.candidate_pool,
                max_distance,
            )

    merged = rrf_merge(vector_hits, text_hits, settings.top_k)
    if vector_hits and vector_hits[0] not in merged:
        # RRF telt per chunk: de dichtstbijzijnde chunk die alleen de vectorleg wint (een
        # FAQ-antwoord, een sjabloonveld) verloor van chunks die in beide legs middelmatig scoren.
        merged = [vector_hits[0], *merged[: settings.top_k - 1]]
    if _asks_for_templates(message):
        merged = _templates_first(merged, [*merged, *vector_hits, *text_hits], settings.top_k)
    merged = _with_site_page(merged, [*vector_hits, *text_hits], settings.top_k)
    # rrf_merge houdt hooguit twee chunks per bron, maar widen maakt van een pagina één blok.
    on_page = {source_key(hit) for hit in merged}
    kept = {_chunk_key(hit) for hit in merged}
    merged += [
        hit
        for hit in vector_hits
        if hit.source_type in ("ak_page", "ar_content")
        and source_key(hit) in on_page
        and _chunk_key(hit) not in kept
    ]
    # De opsomming komt achter de gerangschikte treffers, zonder dubbele bronnen.
    found = {source_key(hit) for hit in merged}
    merged += [hit for hit in taxonomy_hits if source_key(hit) not in found]
    if settings.rag_debug:
        logger.info(
            "RAG %s",
            debug_line(message, embed_text, vector_hits, text_hits, merged, len(taxonomy_hits)),
        )
    return merged
