import json
import re
import secrets
import threading

import markdown
from markdown.extensions import Extension
from markdown.treeprocessors import Treeprocessor

from app.domain.ak_content import AK_CONTENT_ALLOWED_TAGS, AK_CONTENT_SAFE_ATTRS
from app.utils.html import clean_fragment, serialize_fragment


class _TableHeaderScopeTreeprocessor(Treeprocessor):
    def run(self, root: object) -> None:
        for th in root.iter("th"):  # type: ignore[attr-defined]  # ty: ignore[unresolved-attribute]
            th.set("scope", "col")


class _TableHeaderScopeExtension(Extension):
    def extendMarkdown(self, md: markdown.Markdown) -> None:
        md.treeprocessors.register(_TableHeaderScopeTreeprocessor(md), "ak_table_header_scope", 5)


# Lets keyboard users scroll a table that overflows (WCAG 2.1.1).
class _TableTabindexTreeprocessor(Treeprocessor):
    def run(self, root: object) -> None:
        for table in root.iter("table"):  # type: ignore[attr-defined]  # ty: ignore[unresolved-attribute]
            table.set("tabindex", "0")


class _TableTabindexExtension(Extension):
    def extendMarkdown(self, md: markdown.Markdown) -> None:
        md.treeprocessors.register(_TableTabindexTreeprocessor(md), "ak_table_tabindex", 4)


_EXTENSIONS = [
    "tables",
    "pymdownx.tabbed",
    "pymdownx.superfences",
    "pymdownx.details",
    "admonition",
    "attr_list",
    "abbr",
    "md_in_html",
    "footnotes",
    "toc",
    "pymdownx.tasklist",
    "pymdownx.blocks.html",
    _TableHeaderScopeExtension(),
    _TableTabindexExtension(),
]
_EXTENSION_CONFIGS = {
    "pymdownx.tabbed": {"alternate_style": True},
    "toc": {"toc_depth": 3},
    "pymdownx.tasklist": {"custom_checkbox": True, "clickable_checkbox": True},
}

_md = markdown.Markdown(extensions=_EXTENSIONS, extension_configs=_EXTENSION_CONFIGS)

# Markdown instances are stateful and sync endpoints run in a threadpool.
_md_lock = threading.Lock()

# The production CSP blocks inline style attributes.
_STYLE_ATTR_RE = re.compile(r'\s+style="[^"]*"')


def render_ak_markdown(body: str, *, glossary_snippet: str = "") -> str:
    source = body if not glossary_snippet else f"{body}\n\n{glossary_snippet}"
    with _md_lock:
        _md.reset()
        html = _md.convert(source)
    return sanitize_ak_html(_STYLE_ATTR_RE.sub("", html))


_AK_BLOCK_RE = re.compile(
    r'<div class="ak-(list-block|related-block|tags-block|glossary-block)"([^>]*)>\s*</div>'
)
_DATA_CONFIG_RE = re.compile(r"data-config='([^']*)'")
_DATA_VARIANT_RE = re.compile(r'data-variant="([^"]*)"')
_TAGS_BLOCK_VARIANTS = frozenset({"default", "ai-act"})
_JSON_ATTR_ESCAPES = str.maketrans({"<": "\\u003c", ">": "\\u003e", "&": "\\u0026", "'": "\\u0027"})


def _canonical_block(kind: str, attrs: str) -> str:
    if kind == "glossary-block":
        return '<div class="ak-glossary-block"></div>'
    if kind == "tags-block":
        variant = _DATA_VARIANT_RE.search(attrs)
        value = (
            variant.group(1) if variant and variant.group(1) in _TAGS_BLOCK_VARIANTS else "default"
        )
        return f'<div class="ak-tags-block" data-variant="{value}"></div>'
    raw = _DATA_CONFIG_RE.search(attrs)
    if raw is None:
        return ""
    config = raw.group(1)
    try:
        parsed = json.loads(config)
    except ValueError:
        return ""
    if any(char in config for char in "<>&"):
        config = json.dumps(parsed, ensure_ascii=False).translate(_JSON_ATTR_ESCAPES)
    return f"<div class=\"ak-{kind}\" data-config='{config}'></div>"


def sanitize_ak_html(html: str) -> str:
    if not html.strip():
        return ""
    token = f"akblock{secrets.token_hex(8)}n"
    blocks: list[str] = []

    def stash(match: re.Match[str]) -> str:
        blocks.append(_canonical_block(match.group(1), match.group(2)))
        return f"{token}{len(blocks) - 1}x"

    root = clean_fragment(
        _AK_BLOCK_RE.sub(stash, html), AK_CONTENT_ALLOWED_TAGS, AK_CONTENT_SAFE_ATTRS
    )
    token_re = re.compile(re.escape(token) + r"(\d+)x")
    for element in root.iter():
        for name, value in element.attrib.items():
            if token in value:
                element.set(name, token_re.sub("", value))
    return token_re.sub(lambda match: blocks[int(match.group(1))], serialize_fragment(root))
