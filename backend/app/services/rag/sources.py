import re

from app.services.algoritme_version.algoritme_version_service import convert_potential_list
from app.services.rag.chunking import (
    MIN_PIECE_CHARS,
    Chunk,
    SourceChunk,
    _split_sections,
    heading_trails,
    to_plain_text,
)
from app.utils.html import strip_html

_MULTI_SPACE_RE = re.compile(r" {2,}")
# Blokeindes en regeleindes uit de editor; de rest van de tags verdwijnt met de
# tekstknoop-join van strip_html.
_BLOCK_BREAK_RE = re.compile(r"</(p|div|li|ul|ol|h[1-6]|tr|table|blockquote)\s*>", re.I)
_LINE_BREAK_RE = re.compile(r"<br\s*/?>", re.I)

FIELD_TITLES = {
    "summary": "Samenvatting",
    "toelichting": "Toelichting",
    "body": "Inhoud",
    "definition": "Begrip",
    "card": "Kaart",
    "description_short": "Samenvatting",
    "goal": "Doel",
    "impact": "Impact",
    "impacttoetsen": "Impacttoetsen",
    "proportionality": "Proportionaliteit",
    "decision_making_process": "Besluitvorming",
    "lawful_basis": "Wettelijke basis",
    "iama_description": "IAMA",
    "dpia_description": "DPIA",
    "risks": "Risico's",
    "human_intervention": "Menselijke tussenkomst",
    "methods_and_models": "Methoden en modellen",
    "source_data": "Gegevens",
    "profile": "Profiel",
}
# De velden van de metadatastandaard die tekst bevatten. impact,
# decision_making_process, iama_description en dpia_description bestaan niet meer
# in standaard 1.0 (leeg in alle 1509 publicaties) maar blijven staan voor oudere
# standaarden; source_data, methods_and_models, human_intervention, risks en
# impacttoetsen zijn juist de velden die 1.0 wél vult -- en waar vragen over
# gegevens, werking, toezicht en risico's op landen.
PUBLICATION_FIELDS = (
    "description_short",
    "goal",
    "impact",
    "proportionality",
    "decision_making_process",
    "lawful_basis",
    "source_data",
    "methods_and_models",
    "human_intervention",
    "risks",
    "impacttoetsen",
    "iama_description",
    "dpia_description",
)
SJABLOON_FIELDS = (
    "description_short",
    "goal",
    "impacttoetsen",
    "proportionality",
    "lawful_basis",
    "iama_description",
    "risks",
    "human_intervention",
    "methods_and_models",
)
_CARD_GOAL_CHARS = 600
_CARD_PROVIDER_CHARS = 200
_RECORD_FIELD_CHARS = 1200
# Vaste gegevens van een publicatie, in de volgorde waarin ze een algoritme
# plaatsen: wat het is, wie het levert, sinds wanneer.
_PUBLICATION_FACTS = (
    ("status", "Status"),
    ("category", "Categorie"),
    ("publication_category", "Publicatiecategorie"),
    ("type", "Type"),
    ("provider", "Leverancier"),
    ("begin_date", "In gebruik sinds"),
    ("end_date", "Buiten gebruik sinds"),
)


def _text(value) -> str:
    return (value or "").strip() if isinstance(value, str) else ""


def _label(value) -> str:
    return getattr(value, "value", value) or ""


def _rich_text(value) -> str:
    """Registervelden komen uit een editor en staan als HTML in de database: elk
    doel, elke risicoparagraaf. Tags zomaar weghalen plakte het laatste woord van
    een kop aan het eerste van de alinea erna ("afstemmingHet") -- één woord dat
    de tekstleg niet meer vindt en het model verkeerd voorleest. Blokeindes
    worden alinea's, zodat de chunker ze ook nog kan splitsen."""
    text = _text(value)
    if "<" not in text:
        return to_plain_text(text)
    text = _LINE_BREAK_RE.sub("\n", _BLOCK_BREAK_RE.sub("\n\n", text))
    collapsed = _MULTI_SPACE_RE.sub(" ", strip_html(text))
    return to_plain_text(_drop_space_before_punctuation(collapsed))


def _scalar(record, field: str) -> str:
    """Kolommen uit de standaard staan soms als Postgres-array in de database, en
    zo kwam de letterlijke tekst ('{"Openbare orde en veiligheid"}') in elke kaart
    en elke chunkcontext terecht."""
    value = convert_potential_list(_text(getattr(record, field, None)))
    text = (
        ", ".join(part.strip() for part in value if part.strip())
        if isinstance(value, list)
        else value
    )
    return _rich_text(text).replace("\n", " ").strip()


def _fact(label: str, value: str) -> str:
    if not value:
        return ""
    return f"{label}: {value}" if value.endswith((".", "!", "?")) else f"{label}: {value}."


# Een organisatie die een veld leeg laat schrijft er soms "nvt" in. Dat als chunk
# indexeren levert een bron op waarvan het hele antwoord "nvt" is, en het model
# citeert hem dan ook.
_EMPTY_VALUES = frozenset(
    {"nvt", "nietvantoepassing", "geen", "na", "nietbekend", "onbekend", "nnb", "nvtb"}
)
_NON_LETTERS_RE = re.compile(r"[^a-z]")
_PUNCTUATION = frozenset(",.;:!?)")
# strip_html gooit koppen weg, en daarmee de enige aanwijzing bij welke sectie een
# stuk tekst hoort. Op de releasenotes staat de datum in een <h2>: zonder dat wist
# een chunk halverwege de pagina niet van wanneer hij was, en las het model de
# eerste de beste datum als "de nieuwste".
_HEADING_TAG_RE = re.compile(r"<h([1-6])[^>]*>(.*?)</h\1>", re.I | re.S)


def _drop_space_before_punctuation(text: str) -> str:
    """Haalt witruimte vlak voor een leesteken weg: "daar , dit" wordt "daar, dit".

    Een lus in plaats van een regex: de regex liep kwadratisch op lange witruimte
    in CMS-tekst (16k spaties: 4,1 s)."""
    kept: list[str] = []
    for char in text:
        if char in _PUNCTUATION:
            while kept and kept[-1].isspace():
                kept.pop()
        kept.append(char)
    return "".join(kept)


def _says_nothing(body: str) -> bool:
    return _NON_LETTERS_RE.sub("", body.casefold()) in _EMPTY_VALUES


def _field_chunks(record, fields, context_for, chunk_size, chunk_overlap) -> list[SourceChunk]:
    items: list[SourceChunk] = []
    for field in fields:
        body = _rich_text(getattr(record, field, None))
        if not body or _says_nothing(body):
            continue
        for index, piece in enumerate(_split_sections(body, chunk_size, chunk_overlap)):
            items.append(SourceChunk(Chunk(field, index, piece), context_for(field)))
    return items


def publication_context(version, field: str) -> str:
    return (
        f"Algoritme «{_text(version.name)}» van {_text(version.organization)} "
        f"({_scalar(version, 'status')}, {_scalar(version, 'category')}). "
        f"Veld: {FIELD_TITLES[field]}."
    )


def publication_chunks(version, chunk_size: int, chunk_overlap: int) -> list[SourceChunk]:
    return _field_chunks(
        version,
        PUBLICATION_FIELDS,
        lambda f: publication_context(version, f),
        chunk_size,
        chunk_overlap,
    )


def publication_card(version) -> str:
    """De kaart is wat de assistent van een algoritme ziet zonder zijn chunks:
    de vaste gegevens waarop een bezoeker zoekt (publicatiecategorie,
    leverancier, sinds wanneer) plus samenvatting en doel. Lege velden laten
    niets achter; eerder stond in elke kaart 'Type: .'."""
    facts = [f"Algoritme «{_text(version.name)}» van {_text(version.organization)}."]
    for field, label in _PUBLICATION_FACTS:
        value = _scalar(version, field)
        if field == "provider":
            value = value[:_CARD_PROVIDER_CHARS]
        facts.append(_fact(label, value))
    facts.append(_rich_text(version.description_short))
    facts.append(_fact("Doel", _rich_text(version.goal)[:_CARD_GOAL_CHARS]))
    return " ".join(fact for fact in facts if fact).strip()


def publication_record(version) -> str:
    lines = [f"Naam: {_text(version.name)}", f"Organisatie: {_text(version.organization)}"]
    for field, label in _PUBLICATION_FACTS:
        value = _scalar(version, field)
        if value:
            lines.append(f"{label}: {value[:_RECORD_FIELD_CHARS]}")
    empty = []
    for field in PUBLICATION_FIELDS:
        body = _rich_text(getattr(version, field, None))
        if body and not _says_nothing(body):
            lines.append(f"{FIELD_TITLES[field]}: {body[:_RECORD_FIELD_CHARS]}")
        else:
            empty.append(FIELD_TITLES[field])
    # Zonder deze regel bestaat een leeg veld niet voor de assistent, en wordt
    # "wat staat er bij Gegevens?" een algemene weigering in plaats van het
    # antwoord dat er is: de organisatie heeft het niet ingevuld.
    if empty:
        lines.append("Niet ingevuld door de organisatie: " + ", ".join(empty))
    return "\n".join(lines)


def organisation_card(org) -> str:
    card = f"Organisatie {_text(org.official_name)} ({_label(org.type)})."
    alias = _text(getattr(org, "alternative_name", None))
    return f"{card} Ook bekend als: {alias}." if alias else card


def organisation_chunks(org) -> list[SourceChunk]:
    context = f"Organisatie {_text(org.official_name)} ({_label(org.type)})."
    return [SourceChunk(Chunk("profile", 0, organisation_card(org)), context)]


def sjabloon_chunks(
    supplier_name: str, template, chunk_size: int, chunk_overlap: int
) -> list[SourceChunk]:
    def context_for(field: str) -> str:
        return f"Sjabloon «{_text(template.name)}» van leverancier {supplier_name}. Veld: {FIELD_TITLES[field]}."

    return _field_chunks(template, SJABLOON_FIELDS, context_for, chunk_size, chunk_overlap)


_FAQ_FIELD_RE = re.compile(r"(question|answer)(\d+)")


def faq_pairs(bodies: dict[str, str]) -> dict[str, str]:
    """Een antwoord zonder zijn vraag ("answer10") vindt niemand die die vraag stelt."""
    paired = {}
    for key, body in bodies.items():
        match = _FAQ_FIELD_RE.fullmatch(key)
        if match is None:
            paired[key] = body
        elif match.group(1) == "answer":
            question = bodies.get(f"question{match.group(2)}")
            paired[key] = f"{question}\n{body}" if question else body
        elif f"answer{match.group(2)}" not in bodies:
            paired[key] = body
    return paired


_TITLE_FIELDS = ("pageTitle", "title", "title-tag", "title-tag-on-append", "templates")


def page_fields(group_title: str, bodies: dict[str, str]) -> tuple[str, dict[str, str]]:
    """Een los veld "Privacy" of "Sjablonen" zegt als chunk niets; als paginatitel in de
    context maakt het elke chunk van die pagina vindbaar."""
    title = next((bodies[key] for key in _TITLE_FIELDS if bodies.get(key)), group_title)
    return title, faq_pairs({k: v for k, v in bodies.items() if k not in _TITLE_FIELDS})


def ar_content_chunks(
    page_title: str, field_key: str, body: str, is_html: bool, chunk_size: int, chunk_overlap: int
) -> list[SourceChunk]:
    # ponytail: strip_html joins text nodes with " ", doubling spaces at tag
    # boundaries; collapse here rather than touching the shared util. Datzelfde
    # plakken zet ook een spatie voor leestekens ("daar , dit"), wat in elke
    # HTML-chunk terechtkwam.
    if is_html:
        # Koppen eerst naar markdown, zodat de chunker er secties van maakt en de
        # kop in de chunk zelf terechtkomt.
        with_headings = _HEADING_TAG_RE.sub(
            lambda m: f"\n\n{'#' * int(m.group(1))} {strip_html(m.group(2)).strip()}\n\n", body
        )
        raw = _drop_space_before_punctuation(_MULTI_SPACE_RE.sub(" ", strip_html(with_headings)))
    else:
        raw = body
    plain = to_plain_text(raw)
    # Het CMS bevat ook knoplabels en placeholders ("Sluiten", "Zoek een
    # organisatie", "Sitemap"). Als pagina geïndexeerd zijn dat bronnen zonder
    # antwoord, die wel bovenaan kunnen komen bij een korte vraag.
    if len(plain) < MIN_PIECE_CHARS:
        return []
    base = f"Pagina «{page_title}» op de website van het Algoritmeregister."
    items: list[SourceChunk] = []
    pieces = _split_sections(plain, chunk_size, chunk_overlap)
    for index, (piece, trail) in enumerate(zip(pieces, heading_trails(pieces), strict=True)):
        context = f"{base} Onderdeel: {trail}." if trail else base
        items.append(SourceChunk(Chunk(field_key, index, piece), context))
    return items


def embed_text(item: SourceChunk) -> str:
    return f"{item.context}\n{item.chunk.content}"
