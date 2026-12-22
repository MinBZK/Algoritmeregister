from collections.abc import Mapping
from urllib.parse import quote, urlencode

from app.crud.rag_chunk import GLOSSARY_PATH, glossary_anchor

AK_PREFIX = "/nl/algoritmekader"
SJABLONEN_PATH = "/nl/sjablonen"

# ar_content groups render on fixed frontend pages; a group without an entry
# links to the home page rather than to a 404. Derived from the real
# group_key set (app/data/static_content_default.json) matched against the
# `p('<group_key>....')` calls that actually consume each group in
# frontend/app/pages/. Groups with no page consumer today (footer,
# language-disclaimer, Footer: Meedoen, Footer: Zelf aan de slag) and
# "Zoekbalk" (the search bar, embedded on several pages, not owned by one)
# fall through to the default.
_AR_CONTENT_PATHS = {
    "Home": "/nl",
    "Footer: Over": "/nl/footer/over",
    "Footer: Contact": "/nl/footer/contact",
    "Footer: Vragen": "/nl/footer/vragen",
    "Footer: Privacyverklaring": "/nl/footer/privacyverklaring",
    "Footer: Toegankelijkheid": "/nl/footer/toegankelijkheid",
    "Footer: Over algoritmes": "/nl/footer/over-algoritmes",
    "Footer: Archief": "/nl/footer/archief",
    "Footer: Kwetsbaarheid melden": "/nl/footer/kwetsbaarheid-melden",
    "Footer: Release-notes": "/nl/footer/release-notes",
    "Footer: Registreer je algoritme": "/nl/footer/registreer-je-algoritme",
    "Footer: Cookies": "/nl/footer/cookies",
    "Footer: Copyright": "/nl/footer/copyright",
    "Footer: Sitemap": "/nl/footer/sitemap",
    "Footer: Soevereiniteit": "/nl/footer/soevereiniteit",
    "Footer: API": "/nl/footer/api",
    "Dashboard": "/nl/dashboard",
    "Organisatie-overzicht": "/nl/organisatie",
    # No id in the group key -- falls back to the overview, the nearest
    # static ancestor of app/pages/organisatie/[...params].vue.
    "Organisatie-details": "/nl/organisatie",
    "Organisatie niet aangesloten": "/nl/map/organisatie-niet-aangesloten",
    "Organisatie niet gepubliceerd": "/nl/map/organisatie-niet-gepubliceerd",
    "Algoritmes-overzicht": "/nl/algoritme",
    "Sjablonen-overzicht": SJABLONEN_PATH,
}


def ak_page_path(page_path: str) -> str:
    return AK_PREFIX if page_path == "/index" else f"{AK_PREFIX}{page_path}"


def glossary_path(term: str, term_id: int) -> str:
    return f"{AK_PREFIX}{GLOSSARY_PATH}#{glossary_anchor(term, term_id)}"


def publication_path(lars: str) -> str:
    return f"/nl/algoritme/{lars}"


def organisation_path(code: str) -> str:
    return f"/nl/organisatie/{code}"


def ar_content_path(group_key: str) -> str:
    return _AR_CONTENT_PATHS.get(group_key, "/nl")


def ar_content_shown_on_path(group_key: str) -> bool:
    """Of de pagina van ar_content_path de velden van deze groep ook echt toont."""
    return group_key in _AR_CONTENT_PATHS and group_key != "Organisatie-details"


def overview_path(
    organisation_code: str | None = None, filters: Mapping[str, str] | None = None
) -> str:
    # Vaste volgorde: de planner levert filters in wisselende volgorde, en dezelfde vraag
    # hoort dezelfde link te geven.
    params = {"organisation": organisation_code, **dict(sorted((filters or {}).items()))}
    query = urlencode({key: value for key, value in params.items() if value}, quote_via=quote)
    return f"/nl/algoritme?{query}" if query else "/nl/algoritme"
