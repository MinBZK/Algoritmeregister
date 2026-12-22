import re

from bs4 import BeautifulSoup
from lxml import etree  # ty:ignore[unresolved-import]
from lxml.html import Element, HtmlElement, document_fromstring, fragment_fromstring, tostring
from lxml.html.clean import Cleaner
from pydantic import BaseModel, ValidationInfo

# libxml2 keeps a stray "</" as text, where a browser reads what follows as a bogus comment.
_TAG_OPENER_RE = re.compile(r"<(?=[A-Za-z/!?])")


def strip_html(value: str) -> str:
    # Parsing decodes entities, so one pass turns "&lt;script&gt;" into a live tag.
    while value.strip():
        try:
            plain_text = " ".join(etree.XPath("//text()")(document_fromstring(value)))
        except etree.ParserError:
            return ""
        if plain_text == value:
            break
        value = plain_text
    return _TAG_OPENER_RE.sub("< ", value)


_MARKDOWN_SPECIAL = frozenset("\\`*_{}[]()<>#+!|~")


def escape_markdown(value: str) -> str:
    return "".join("\\" + ch if ch in _MARKDOWN_SPECIAL else ch for ch in value)


def sanitize_string_fields(cls, value, info: ValidationInfo):
    if not isinstance(value, str) or not value:
        return value

    field_name = info.field_name
    if field_name not in cls.model_fields:
        return value

    extra = cls.model_fields[field_name].json_schema_extra
    allowed_tags = extra.get("allowed_html_tags") if extra else None
    if not allowed_tags:
        return strip_html(value)

    return sanitize_html(value, allowed_tags)


def strip_nested_html(value):
    if type(value) is str:
        return strip_html(value)
    if isinstance(value, list | tuple | set | frozenset):
        return type(value)(strip_nested_html(item) for item in value)
    if isinstance(value, dict):
        return {strip_nested_html(key): strip_nested_html(item) for key, item in value.items()}
    if isinstance(value, BaseModel):
        return value.model_copy(update={name: strip_nested_html(field) for name, field in value})
    return value


_QUILL_BULLET_KINDS = frozenset({"bullet", "checked", "unchecked"})


def quill_lists_to_semantic(value: str) -> str:
    if "data-list" not in value:
        return value
    root = fragment_fromstring(value, create_parent="div")
    for ol in root.xpath("//ol[li[@data-list]]"):
        _replace_with_lists(ol, _list_runs(ol))
    return (root.text or "") + "".join(tostring(child, encoding="unicode") for child in root)


def _list_runs(ol) -> list[tuple[str, list]]:
    runs: list[tuple[str, list]] = []
    for item in ol:
        kind = "ul" if item.get("data-list") in _QUILL_BULLET_KINDS else "ol"
        if runs and runs[-1][0] == kind:
            runs[-1][1].append(item)
        else:
            runs.append((kind, [item]))
    return runs


def _replace_with_lists(ol, runs: list[tuple[str, list]]) -> None:
    parent = ol.getparent()
    position = parent.index(ol)
    tail = ol.tail
    parent.remove(ol)
    lists = []
    for kind, items in runs:
        new_list = Element(kind)
        new_list.extend(items)
        lists.append(new_list)
    for offset, new_list in enumerate(lists):
        parent.insert(position + offset, new_list)
    if lists:
        lists[-1].tail = tail


def sanitize_html(value: str, allowed_tags: list[str], safe_attrs: list[str] | None = None):
    if not value.strip():
        return ""
    cleaner = Cleaner(
        allow_tags=allowed_tags,
        style=True,
        kill_tags=["script", "style"],
        safe_attrs_only=True,
        safe_attrs=safe_attrs if safe_attrs is not None else [],
    )
    result = cleaner.clean_html(value)
    return result


_KILLED_WITH_CONTENT = [
    "script",
    "style",
    "iframe",
    "frame",
    "frameset",
    "object",
    "embed",
    "applet",
    "noscript",
    "template",
    "svg",
    "math",
    "textarea",
    "select",
    "title",
]


def clean_fragment(value: str, allowed_tags: list[str], safe_attrs: list[str]) -> HtmlElement:
    root = fragment_fromstring(value, create_parent="div")
    Cleaner(
        scripts=True,
        javascript=True,
        comments=True,
        style=True,
        inline_style=True,
        links=True,
        meta=True,
        page_structure=True,
        processing_instructions=True,
        embedded=True,
        frames=True,
        forms=False,
        annoying_tags=True,
        remove_unknown_tags=False,
        allow_tags=[*allowed_tags, "div"],
        kill_tags=_KILLED_WITH_CONTENT,
        safe_attrs_only=True,
        safe_attrs=safe_attrs,
    )(root)
    root.attrib.clear()
    return root


def serialize_fragment(root: HtmlElement) -> str:
    serialized = tostring(root, encoding="unicode", method="html")
    return serialized.removeprefix("<div>").removesuffix("</div>")


def get_static_html(input: str) -> dict:
    static_content = {}
    soup = BeautifulSoup(input, "lxml")
    for div in soup.findAll("div", attrs={"class": re.compile("scrape-element")}):  # ty:ignore[unknown-argument]
        static_content[div.get("id")] = str(div)
    for div in soup.findAll("div", attrs={"id": re.compile("^table-types-*")}):  # ty:ignore[unknown-argument]
        static_content[div.get("id")] = str(div)
    for div in soup.findAll("div", attrs={"id": re.compile("^table-kwaliteitsregimes-*")}):  # ty:ignore[unknown-argument]
        static_content[div.get("id")] = str(div)
    return static_content
