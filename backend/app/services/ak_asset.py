"""Business rules for AK media assets: type detection, SVG sanitisation, alt
text, storage keys.
"""

from __future__ import annotations

import posixpath
import re
import struct
from urllib.parse import unquote, urlparse

from lxml import etree  # ty:ignore[unresolved-import]

from app.domain.errors import EntityValidationError

MIME_PNG = "image/png"
MIME_JPEG = "image/jpeg"
MIME_GIF = "image/gif"
MIME_WEBP = "image/webp"
MIME_SVG = "image/svg+xml"
MIME_PDF = "application/pdf"

# Closed allow-list: this is what stands between an upload and stored XSS.
ALLOWED_IMAGE_MIME_TYPES: dict[str, str] = {
    MIME_PNG: ".png",
    MIME_JPEG: ".jpg",
    MIME_GIF: ".gif",
    MIME_WEBP: ".webp",
    MIME_SVG: ".svg",
}
ALLOWED_DOCUMENT_MIME_TYPES: dict[str, str] = {MIME_PDF: ".pdf"}
ALLOWED_ASSET_MIME_TYPES: dict[str, str] = {
    **ALLOWED_IMAGE_MIME_TYPES,
    **ALLOWED_DOCUMENT_MIME_TYPES,
}

MAX_ASSET_BYTES = 10 * 1024 * 1024

_USELESS_ALT_TEXTS = {
    "",
    "image",
    "images",
    "img",
    "afbeelding",
    "plaatje",
    "figuur",
    "figure",
    "screenshot",
    "schermafbeelding",
    "format",
    "foto",
    "photo",
    "logo",
    "icon",
    "icoon",
    "picture",
    "plaat",
}

# Separate anchored checks rather than one `.*`-wrapped alternation, which
# backtracks super-linearly on attacker-influencable input.
_WHITESPACE_RE = re.compile(r"\s")
_IMAGE_EXTENSION_ALT_RE = re.compile(r"\.(?:png|jpe?g|gif|webp|svg)$", re.IGNORECASE)
_HEX_RUN_RE = re.compile(r"[0-9a-f]{8,}", re.IGNORECASE)

_UNSAFE_KEY_CHARS_RE = re.compile(r"[^A-Za-z0-9._/-]+")


# -- Type detection ------------------------------------------------------------


def sniff_image_mime_type(body: bytes) -> str | None:
    """The image type according to the bytes, or ``None`` -- never from a
    filename or a remote ``Content-Type``.
    """
    if len(body) < 12:
        return None

    if body.startswith(b"\x89PNG\r\n\x1a\n"):
        return MIME_PNG
    if body.startswith(b"\xff\xd8\xff"):
        return MIME_JPEG
    if body.startswith((b"GIF87a", b"GIF89a")):
        return MIME_GIF
    if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
        return MIME_WEBP

    # SVG is text: look for an <svg> root in the leading chunk.
    head = body[:2048].lstrip(b"\xef\xbb\xbf").lstrip()
    if head.startswith(b"<") and re.search(rb"<svg[\s>]", head, re.IGNORECASE):
        return MIME_SVG

    return None


def read_image_dimensions(body: bytes, mime_type: str) -> tuple[int | None, int | None]:
    """``(width, height)`` in pixels, or ``(None, None)``.

    Hand-parsed: Pillow is only a transitive dependency here.
    """
    readers = {
        MIME_PNG: _read_png_dimensions,
        MIME_GIF: _read_gif_dimensions,
        MIME_WEBP: _read_webp_dimensions,
        MIME_JPEG: _read_jpeg_dimensions,
    }
    reader = readers.get(mime_type)
    if reader is None:
        return None, None

    try:
        return reader(body)
    except (struct.error, IndexError, ValueError):
        return None, None


def _read_png_dimensions(body: bytes) -> tuple[int | None, int | None]:

    if len(body) < 24 or body[12:16] != b"IHDR":
        return None, None
    width, height = struct.unpack(">II", body[16:24])

    return int(width), int(height)


def _read_gif_dimensions(body: bytes) -> tuple[int | None, int | None]:
    if len(body) < 10:
        return None, None
    width, height = struct.unpack("<HH", body[6:10])

    return int(width), int(height)


def _read_webp_dimensions(body: bytes) -> tuple[int | None, int | None]:
    """Simple lossy and lossless only; the extended VP8X form falls through."""
    chunk = body[12:16]
    if chunk == b"VP8 " and len(body) >= 30:
        width, height = struct.unpack("<HH", body[26:30])
        return int(width) & 0x3FFF, int(height) & 0x3FFF
    if chunk == b"VP8L" and len(body) >= 25:
        bits = int.from_bytes(body[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1

    return None, None


def _read_jpeg_dimensions(body: bytes) -> tuple[int | None, int | None]:
    """Walk JPEG segment markers to the first Start-Of-Frame -- the frame size
    has no fixed offset.
    """
    index = 2  # skip SOI
    length = len(body)
    while index + 9 < length:
        if body[index] != 0xFF:
            index += 1
            continue

        marker = body[index + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            index += 2
            continue
        # SOFn, excluding DHT/JPG/DAC which share the 0xC_ high nibble.
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", body[index + 5 : index + 9])
            return int(width), int(height)

        segment_length = struct.unpack(">H", body[index + 2 : index + 4])[0]
        if segment_length < 2:
            return None, None
        index += 2 + segment_length

    return None, None


def check_asset_size(size: int) -> None:
    """``EntityValidationError`` when an upload of ``size`` bytes is over the cap."""
    if size > MAX_ASSET_BYTES:
        raise EntityValidationError(
            f"Bestand is te groot ({size / 1024 / 1024:.1f} MB); "
            f"maximum is {MAX_ASSET_BYTES // 1024 // 1024} MB."
        )


def validate_image(body: bytes, *, declared_mime_type: str | None = None) -> str:
    """The trusted mime type, or ``EntityValidationError``. Always from the
    bytes; ``declared_mime_type`` only appears in the message.
    """
    if not body:
        raise EntityValidationError("Bestand is leeg.")
    check_asset_size(len(body))

    sniffed = sniff_image_mime_type(body)
    if sniffed is None:
        declared = f" (server meldde {declared_mime_type!r})" if declared_mime_type else ""
        raise EntityValidationError(
            "Bestand is geen ondersteunde afbeelding"
            f"{declared}. Toegestaan: {', '.join(sorted(ALLOWED_IMAGE_MIME_TYPES))}."
        )

    return sniffed


def is_document(mime_type: str) -> bool:
    return mime_type in ALLOWED_DOCUMENT_MIME_TYPES


def validate_upload(body: bytes, *, declared_mime_type: str | None = None) -> str:
    """Like ``validate_image``, but a PDF is accepted too. Only ``%PDF-`` at
    offset 0 counts, so a file cannot be HTML and PDF at once.
    """
    if not body:
        raise EntityValidationError("Bestand is leeg.")
    check_asset_size(len(body))

    if body.startswith(b"%PDF-"):
        return MIME_PDF
    sniffed = sniff_image_mime_type(body)
    if sniffed is None:
        declared = f" (server meldde {declared_mime_type!r})" if declared_mime_type else ""
        raise EntityValidationError(
            "Bestand is geen ondersteunde afbeelding of pdf"
            f"{declared}. Toegestaan: {', '.join(sorted(ALLOWED_ASSET_MIME_TYPES))}."
        )

    return sniffed


# -- SVG sanitisation ----------------------------------------------------------

_SVG_SCRIPT_RE = re.compile(rb"<\s*script\b.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL)
_SVG_SELF_CLOSING_SCRIPT_RE = re.compile(rb"<\s*script\b[^>]*/\s*>", re.IGNORECASE)
_SVG_FOREIGN_OBJECT_RE = re.compile(
    rb"<\s*foreignObject\b.*?<\s*/\s*foreignObject\s*>", re.IGNORECASE | re.DOTALL
)
# One `\s`, not `\s+`: the latter backtracks quadratically here.
_SVG_EVENT_ATTR_RE = re.compile(rb"""\son[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", re.IGNORECASE)
# One character class, not two optional groups -- that would backtrack.
_SVG_JS_URL_RE = re.compile(
    rb"""(?:xlink:)?(?:href|src)\s*=[\s"']*javascript:[^"'>\s]*["']?""",
    re.IGNORECASE,
)


def sanitise_svg(body: bytes) -> bytes:
    """Strip the script-bearing constructs from an SVG.

    An SVG served from our own origin can be opened directly in a tab and run
    script, so this is a stored-XSS vector however the page embeds it.
    """
    cleaned = _SVG_SCRIPT_RE.sub(b"", body)
    cleaned = _SVG_SELF_CLOSING_SCRIPT_RE.sub(b"", cleaned)
    cleaned = _SVG_FOREIGN_OBJECT_RE.sub(b"", cleaned)
    cleaned = _SVG_EVENT_ATTR_RE.sub(b"", cleaned)
    cleaned = _SVG_JS_URL_RE.sub(b"", cleaned)

    return cleaned


_SVG_PARSER = etree.XMLParser(
    resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False
)
_SVG_DROPPED_ELEMENTS = {"script", "foreignobject"}
_SVG_ANIMATION_ELEMENTS = {"animate", "animatemotion", "animatetransform", "set"}
_XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
_URL_SCHEME_RE = re.compile(r"^([a-z][a-z0-9+.-]*):", re.IGNORECASE)
_SAFE_URL_SCHEMES = {"http", "https", "mailto"}
_SAFE_DATA_URL_RE = re.compile(r"^data:image/(?:png|jpeg|gif|webp)[;,]", re.IGNORECASE)
_ENTITY_DECLARATION_RE = re.compile(rb"<!ENTITY", re.IGNORECASE)


def _local_name(name: object) -> str:
    return etree.QName(name).localname.lower() if isinstance(name, str) else ""


def _is_safe_href(value: str) -> bool:
    compact = "".join(ch for ch in value if ch > " ")
    if compact.startswith("#"):
        return True
    scheme = _URL_SCHEME_RE.match(compact)
    if scheme is None:
        return True  # relative: stays on our own origin
    if scheme.group(1).lower() == "data":
        return bool(_SAFE_DATA_URL_RE.match(compact))
    return scheme.group(1).lower() in _SAFE_URL_SCHEMES


def _is_dangerous_animation(element: etree._Element) -> bool:
    target = (element.get("attributeName") or "").strip().lower()
    return target.startswith("on") or target in {"href", "xlink:href"}


def _is_dropped(element: etree._Element) -> bool:
    name = _local_name(element.tag)
    return name in _SVG_DROPPED_ELEMENTS or (
        name in _SVG_ANIMATION_ELEMENTS and _is_dangerous_animation(element)
    )


def _is_unsafe_attribute(element: etree._Element, attribute: str) -> bool:
    attribute_name = _local_name(attribute)
    unsafe_link = attribute_name == "href" or attribute == _XLINK_HREF
    return attribute_name.startswith("on") or (
        unsafe_link and not _is_safe_href(element.attrib[attribute])
    )


def _strip_unsafe_attributes(element: etree._Element) -> bool:
    unsafe = [attribute for attribute in element.attrib if _is_unsafe_attribute(element, attribute)]
    for attribute in unsafe:
        del element.attrib[attribute]
    return bool(unsafe)


def clean_svg_tree(body: bytes) -> bytes:
    if _ENTITY_DECLARATION_RE.search(body):
        raise EntityValidationError("SVG met entity-declaraties wordt niet geaccepteerd.")
    try:
        root = etree.fromstring(body, parser=_SVG_PARSER)
    except etree.XMLSyntaxError as e:
        raise EntityValidationError("SVG kon niet als XML worden gelezen.") from e

    changed = False
    for element in list(root.iter()):
        if _is_dropped(element):
            parent = element.getparent()
            if parent is not None:
                parent.remove(element)
                changed = True
            continue
        changed = _strip_unsafe_attributes(element) or changed

    if _local_name(root.tag) in _SVG_DROPPED_ELEMENTS:
        raise EntityValidationError("SVG bevat alleen niet-toegestane inhoud.")
    return etree.tostring(root.getroottree(), encoding="utf-8") if changed else body


def prepare_asset_bytes(body: bytes, mime_type: str) -> bytes:
    """The bytes as they should be stored: SVG sanitised, everything else as-is."""
    return sanitise_svg(clean_svg_tree(body)) if mime_type == MIME_SVG else body


# -- Alt text ------------------------------------------------------------------


def _is_filename_like(text: str) -> bool:
    """True for a single token that reads as a filename or an opaque id."""
    if _WHITESPACE_RE.search(text):
        return False

    return bool(_IMAGE_EXTENSION_ALT_RE.search(text) or _HEX_RUN_RE.search(text))


def alt_text_needs_review(alt_text: str | None) -> bool:
    """True when an editor has to look at this alt text."""
    if alt_text is None:
        return True

    stripped = alt_text.strip()
    if stripped.lower() in _USELESS_ALT_TEXTS:
        return True
    if _is_filename_like(stripped):
        return True

    return len(stripped) < 4


# -- Keys and URLs -------------------------------------------------------------


def _slugify_host(host: str) -> str:
    return _UNSAFE_KEY_CHARS_RE.sub("-", host.lower()).strip("-")


def storage_key_for_remote(url: str, mime_type: str) -> str:
    """``extern/<host>/<basename><ext>``, so a re-run lands on the same key."""
    parsed = urlparse(url)
    host = _slugify_host(parsed.hostname or "onbekend")
    basename = posixpath.basename(unquote(parsed.path)) or "bestand"

    extension = ALLOWED_IMAGE_MIME_TYPES.get(mime_type, "")
    stem = basename
    for known in ALLOWED_IMAGE_MIME_TYPES.values():
        if stem.lower().endswith(known):
            stem = stem[: -len(known)]
            break
    # `.jpeg` maps to `.jpg`, so strip it too.
    if stem.lower().endswith(".jpeg"):
        stem = stem[: -len(".jpeg")]

    stem = _UNSAFE_KEY_CHARS_RE.sub("-", stem).strip("-.") or "bestand"

    return f"extern/{host}/{stem}{extension}"


def storage_key_for_source_file(rel_path: str) -> str:
    """Mirrors the ``docs/``-relative source path."""
    return _UNSAFE_KEY_CHARS_RE.sub("-", rel_path.lstrip("/"))


def public_url_for(storage_key: str) -> str:
    """Root-relative, so ``img-src 'self'`` covers it without widening."""
    return f"/api/media/{storage_key.lstrip('/')}"
