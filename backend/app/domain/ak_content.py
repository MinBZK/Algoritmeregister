import enum
import json
import re
from typing import Any


class AkPageType(enum.StrEnum):
    """What kind of content page this is.

    ``SECTION`` and ``PAGE`` make up the navigable tree. The other three are the
    items that are kept out of the navigation (``in_navigation = False``) and
    surfaced through filterable tables instead.
    """

    SECTION = "SECTION"
    PAGE = "PAGE"
    VEREISTE = "VEREISTE"
    MAATREGEL = "MAATREGEL"
    HULPMIDDEL = "HULPMIDDEL"


class AkTaxonomyType(enum.StrEnum):
    """Which vocabulary a taxonomy term belongs to.

    Each is a closed set of labels that vereisten/maatregelen/hulpmiddelen are
    tagged with (``ak_page_term``). The first four are the general-purpose axes;
    the remaining seven are the AI-verordening-specific axes used only on
    vereisten.
    """

    ONDERWERP = "ONDERWERP"
    LEVENSCYCLUS = "LEVENSCYCLUS"
    ROL = "ROL"
    CATEGORIE = "CATEGORIE"
    SOORT_TOEPASSING = "SOORT_TOEPASSING"
    RISICOGROEP = "RISICOGROEP"
    ROL_AI_ACT = "ROL_AI_ACT"
    SYSTEEMRISICO = "SYSTEEMRISICO"
    TRANSPARANTIEVERPLICHTING = "TRANSPARANTIEVERPLICHTING"
    OPEN_SOURCE = "OPEN_SOURCE"
    STATUS_VEREISTE = "STATUS_VEREISTE"


class AkPageRedirectReason(enum.StrEnum):
    """Why an old URL now redirects to a page.

    ``MIGRATION`` is set in bulk by the one-time import from the MkDocs site;
    ``MOVE`` and ``RENAME`` are set automatically whenever the CMS changes a
    page's path (D4) — never entered by hand.
    """

    MIGRATION = "MIGRATION"
    MOVE = "MOVE"
    RENAME = "RENAME"


_GENERAL_AXES = (AkTaxonomyType.ROL, AkTaxonomyType.LEVENSCYCLUS, AkTaxonomyType.ONDERWERP)

CLASSIFICATION_AXES: dict[AkPageType, tuple[AkTaxonomyType, ...]] = {
    AkPageType.VEREISTE: (
        *_GENERAL_AXES,
        AkTaxonomyType.SOORT_TOEPASSING,
        AkTaxonomyType.RISICOGROEP,
        AkTaxonomyType.ROL_AI_ACT,
        AkTaxonomyType.TRANSPARANTIEVERPLICHTING,
        AkTaxonomyType.SYSTEEMRISICO,
        AkTaxonomyType.OPEN_SOURCE,
        AkTaxonomyType.STATUS_VEREISTE,
    ),
    AkPageType.MAATREGEL: _GENERAL_AXES,
    AkPageType.HULPMIDDEL: (*_GENERAL_AXES, AkTaxonomyType.CATEGORIE),
}

RELATION_TARGETS: dict[AkPageType, tuple[AkPageType, ...]] = {
    AkPageType.MAATREGEL: (AkPageType.VEREISTE,),
    AkPageType.HULPMIDDEL: (AkPageType.MAATREGEL, AkPageType.VEREISTE),
}

WETGEVING_BY_CODE: dict[str, str] = {
    "aia": "AI-verordening",
    "avg": "Algemene Verordening Gegevensbescherming",
    "grw": "Grondwet",
    "awb": "Algemene wet bestuursrecht",
    "woo": "Wet open overheid",
    "dat": "Databankenwet",
    "bzk": "BZK/Algoritmeregister",
    "bio": "Baseline Informatiebeveiliging Overheid",
    "aut": "Auteursrecht",
    "arc": "Archiefwet",
}

LEVENSCYCLUS_BY_CODE: dict[str, str] = {
    "org": "Organisatieverantwoordelijkheden",
    "pba": "Probleemanalyse",
    "owp": "Ontwerp",
    "dat": "Dataverkenning en datapreparatie",
    "owk": "Ontwikkelen",
    "ver": "Verificatie en validatie",
    "imp": "Implementatie",
    "mon": "Monitoring en beheer",
    "uit": "Uitfaseren",
}

URN_CODES: dict[AkPageType, tuple[str, dict[str, str]]] = {
    AkPageType.VEREISTE: ("ver", WETGEVING_BY_CODE),
    AkPageType.MAATREGEL: ("mtr", LEVENSCYCLUS_BY_CODE),
}


def derive_child_page_type(
    parent_type: AkPageType | None, sibling_types: set[AkPageType]
) -> AkPageType:
    parent_type = parent_type or AkPageType.SECTION
    if parent_type is not AkPageType.SECTION:
        return parent_type
    if len(sibling_types) == 1 and (only := next(iter(sibling_types))) in CLASSIFICATION_AXES:
        return only
    return AkPageType.PAGE


LIST_BLOCK_MARKER = "ak-list-block"
_LIST_BLOCK_RE = re.compile(r"""<div class="ak-list-block"([^>]*)>\s*</div>""")
_DATA_CONFIG_RE = re.compile(r"data-config='([^']*)'")


def parse_list_blocks(body: str | None) -> list[dict[str, Any]]:
    configs: list[dict[str, Any]] = []
    for match in _LIST_BLOCK_RE.finditer(body or ""):
        raw = _DATA_CONFIG_RE.search(match.group(1))
        if raw is None:
            continue
        try:
            config = json.loads(raw.group(1))
        except ValueError:
            continue
        if isinstance(config, dict) and config.get("pageType") in CLASSIFICATION_AXES:
            configs.append(config)
    return configs


AK_CONTENT_ALLOWED_TAGS = [
    "p",
    "br",
    "hr",
    "div",
    "span",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "ul",
    "ol",
    "li",
    "dl",
    "dt",
    "dd",
    "a",
    "img",
    "abbr",
    "strong",
    "em",
    "b",
    "i",
    "u",
    "s",
    "del",
    "ins",
    "mark",
    "sub",
    "sup",
    "small",
    "blockquote",
    "pre",
    "code",
    "kbd",
    "table",
    "caption",
    "thead",
    "tbody",
    "tfoot",
    "tr",
    "th",
    "td",
    "details",
    "summary",
    "input",
    "label",
]
AK_CONTENT_SAFE_ATTRS = [
    "href",
    "src",
    "alt",
    "title",
    "width",
    "height",
    "class",
    "id",
    "lang",
    "target",
    "rel",
    "start",
    "value",
    "scope",
    "colspan",
    "rowspan",
    "tabindex",
    "open",
    "type",
    "name",
    "checked",
    "disabled",
    "for",
    "data-search-exclude",
    "role",
    "aria-label",
    "aria-labelledby",
    "aria-describedby",
    "aria-hidden",
    "loading",
    "dir",
]


def urn_in_use_message(urn: str) -> str:
    return f"AK_URN_EXISTS: '{urn}' hoort al bij een andere pagina"


def split_urn(urn: str) -> tuple[str, str]:
    code, _, number = urn.rsplit(":", 1)[-1].partition("-")
    return code, number


def wetgeving_from_urn(page_type: AkPageType, urn: str | None) -> str | None:
    if page_type is not AkPageType.VEREISTE or not urn:
        return None
    return WETGEVING_BY_CODE.get(split_urn(urn)[0])
