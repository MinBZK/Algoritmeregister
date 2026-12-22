import re
from html import unescape
from urllib.parse import urldefrag, urljoin

from requests.utils import requote_uri

LINK_ATTR_RE = re.compile(r'(?<![\w-])(?:href|src)="([^"]*)"')
TEXT_URL_RE = re.compile(
    r"(https?://[a-zA-Z0-9\-._~:/?#[\]@!$&'()*+,;=%]+|www\.[a-zA-Z0-9\-._~:/?#[\]@!$&'()*+,;=%]+)"
)
TAG_RE = re.compile(r"<[^>]*>")
SKIPPED_LINK_PREFIXES = ("#", "mailto:", "tel:", "javascript:", "data:")
TRAILING_PUNCTUATION = ".,;:!?')]"


def extract_links(html: str, page_url: str) -> list[str]:
    """Unique absolute URLs of every ``href``/``src`` in ``html``, resolved
    against ``page_url`` the way a browser would."""
    links: dict[str, str] = {}
    for raw in LINK_ATTR_RE.findall(html):
        target = unescape(raw).strip()
        if not target or target.startswith(SKIPPED_LINK_PREFIXES):
            continue
        url = requote_uri(urljoin(page_url, target))
        links.setdefault(urldefrag(url).url, url)
    return list(links.values())


def extract_text_urls(text: str) -> list[str]:
    """URLs written out in the visible text of ``text``; markup is ignored."""
    visible = unescape(TAG_RE.sub(" ", text))
    urls = []
    for match in TEXT_URL_RE.findall(visible):
        url = match.rstrip(TRAILING_PUNCTUATION)
        if url.startswith("www."):
            url = f"https://{url}"
        urls.append(requote_uri(url))
    return urls


def find_links(value: object, base_url: str) -> list[str]:
    """Unique URLs in ``value``: link targets and URLs in the text, also inside
    nested lists and dicts."""
    found: dict[str, str] = {}
    _collect(value, base_url, found)
    return list(found.values())


def _collect(value: object, base_url: str, found: dict[str, str]) -> None:
    if isinstance(value, str):
        for url in [*extract_links(value, base_url), *extract_text_urls(value)]:
            found.setdefault(urldefrag(url).url, url)
    elif isinstance(value, dict):
        for item in value.values():
            _collect(item, base_url, found)
    elif isinstance(value, list | tuple):
        for item in value:
            _collect(item, base_url, found)
