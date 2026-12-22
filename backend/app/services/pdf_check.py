"""Upload gate for PDFs: no active content, and the basics a screen reader needs.

Blocks rather than strips: removing objects from a PDF can break its tag
structure, and a repaired file is the author's job, not ours. See
the internal design notes, fase 2.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, NameObject

from app.domain.errors import EntityValidationError

PDF_MAGIC = b"%PDF-"
BOOKMARKS_FROM_PAGES = 5

_SCRIPT_KEYS = {"/JS", "/JavaScript"}
_EMBEDDED_FILE_KEYS = {"/EmbeddedFiles", "/EF"}
_FORBIDDEN_ACTIONS = {
    "/JavaScript": "JavaScript",
    "/Launch": "een actie die een ander programma of bestand start",
    "/SubmitForm": "een formulier dat gegevens verstuurt",
    "/ImportData": "een formulier dat gegevens ophaalt",
    "/GoToR": "een verwijzing naar een ander pdf-bestand",
    "/GoToE": "een verwijzing naar een ingesloten bestand",
    "/Rendition": "multimedia",
    "/Movie": "multimedia",
    "/Sound": "multimedia",
}
_MULTIMEDIA_SUBTYPES = {"/RichMedia", "/Movie", "/Sound", "/Screen", "/3D"}
_URI_SCHEME_RE = re.compile(r"^([a-z][a-z0-9+.-]*):")
_SCRIPT_URI_SCHEMES = {"javascript", "vbscript", "data"}


@dataclass(frozen=True)
class PdfReport:
    title: str
    page_count: int


@dataclass
class _Findings:
    active: set[str] = field(default_factory=set)
    figures: int = 0
    figures_without_alt: int = 0


def check_pdf(body: bytes) -> PdfReport:
    """The PDF's title and page count, or ``EntityValidationError`` listing
    every reason it cannot be published.
    """
    if not body.startswith(PDF_MAGIC):
        raise EntityValidationError("Bestand is geen pdf.")

    try:
        reader = PdfReader(BytesIO(body), strict=False)
        encrypted = reader.is_encrypted
    except (PdfReadError, ValueError, KeyError, TypeError) as e:
        raise EntityValidationError("De pdf kon niet worden gelezen.") from e
    if encrypted:
        raise EntityValidationError(
            "De pdf is versleuteld of met een wachtwoord beveiligd. "
            "Een schermlezer kan zo'n pdf niet altijd lezen; upload een onbeveiligde versie."
        )

    try:
        root = reader.root_object
        findings = _scan(reader.trailer, _figure_types(root))
        page_count = len(reader.pages)
        title = _title(reader)
        problems = [f"De pdf bevat {reason}." for reason in sorted(findings.active)]
        problems += _accessibility_problems(root, title, page_count, findings)
    except (
        PdfReadError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
    ) as e:
        raise EntityValidationError("De pdf kon niet worden gelezen.") from e

    if problems:
        raise EntityValidationError(
            "Deze pdf kan niet worden geüpload:\n" + "\n".join(f"- {p}" for p in problems)
        )

    return PdfReport(title=title, page_count=page_count)


def _accessibility_problems(
    root: DictionaryObject, title: str, page_count: int, findings: _Findings
) -> list[str]:
    problems = []
    mark_info = _resolve(root.get("/MarkInfo"))
    marked = isinstance(mark_info, DictionaryObject) and bool(_resolve(mark_info.get("/Marked")))
    if not marked or not isinstance(_resolve(root.get("/StructTreeRoot")), DictionaryObject):
        problems.append(
            "De pdf is niet getagd. Een schermlezer kan de koppen, lijsten en "
            "leesvolgorde dan niet lezen. Exporteer opnieuw met tags (bijv. in Word: "
            "Opties → 'Documentstructuurlabels voor toegankelijkheid')."
        )
    if not str(root.get("/Lang") or "").strip():
        problems.append("De pdf heeft geen taal ingesteld.")
    if not title:
        problems.append(
            "De pdf heeft geen documenttitel. Vul de titel in bij de eigenschappen "
            "van het brondocument en exporteer opnieuw."
        )
    if not _shows_document_title(root):
        problems.append(
            "De pdf-lezer toont de bestandsnaam in plaats van de documenttitel. Zet "
            "'Documenttitel weergeven' aan (Acrobat: Eigenschappen → Beginweergave) of "
            "exporteer opnieuw vanuit Word."
        )
    if page_count >= BOOKMARKS_FROM_PAGES and not _has_bookmarks(root):
        problems.append(
            f"De pdf heeft geen bladwijzers. Vanaf {BOOKMARKS_FROM_PAGES} pagina's zijn die "
            "nodig om te navigeren en te zien waar je bent. Exporteer opnieuw met bladwijzers "
            "(in Word: Opties → 'Bladwijzers maken met koppen')."
        )
    if findings.figures_without_alt:
        problems.append(_missing_alt_problem(findings))
    return problems


def _missing_alt_problem(findings: _Findings) -> str:
    if findings.figures == 1:
        return "De afbeelding in de pdf heeft geen alt-tekst."
    missing = findings.figures_without_alt
    verb = "heeft" if missing == 1 else "hebben"
    return f"{missing} van de {findings.figures} afbeeldingen {verb} geen alt-tekst."


def _shows_document_title(root: DictionaryObject) -> bool:
    preferences = _resolve(root.get("/ViewerPreferences"))
    return isinstance(preferences, DictionaryObject) and bool(
        _resolve(preferences.get("/DisplayDocTitle"))
    )


def _has_bookmarks(root: DictionaryObject) -> bool:
    outlines = _resolve(root.get("/Outlines"))
    return isinstance(outlines, DictionaryObject) and "/First" in outlines


def _title(reader: PdfReader) -> str:
    info_title = reader.metadata.title if reader.metadata else None
    if info_title and str(info_title).strip():
        return str(info_title).strip()
    xmp = reader.xmp_metadata
    dc_title = xmp.dc_title if xmp else None
    if dc_title:
        for value in dc_title.values():
            if str(value).strip():
                return str(value).strip()
    return ""


def _figure_types(root: DictionaryObject) -> set[str]:
    types = {"/Figure"}
    tree = _resolve(root.get("/StructTreeRoot"))
    role_map = _resolve(tree.get("/RoleMap")) if isinstance(tree, DictionaryObject) else None
    if isinstance(role_map, DictionaryObject):
        for custom, standard in role_map.items():
            if standard == "/Figure":
                types.add(str(custom))
    return types


def _scan(start: object, figure_types: set[str]) -> _Findings:
    findings = _Findings()
    seen: set[tuple[int, int]] = set()
    stack: list[object] = [start]
    while stack:
        node = stack.pop()
        if isinstance(node, IndirectObject):
            ref = (node.idnum, node.generation)
            if ref in seen:
                continue
            seen.add(ref)
            node = node.get_object()
        if isinstance(node, DictionaryObject):
            _inspect(node, figure_types, findings)
            stack.extend(node.values())
        elif isinstance(node, ArrayObject):
            stack.extend(node)
    return findings


def _inspect(node: DictionaryObject, figure_types: set[str], findings: _Findings) -> None:
    keys = set(node.keys())
    if keys & _SCRIPT_KEYS:
        findings.active.add("JavaScript")
    if keys & _EMBEDDED_FILE_KEYS:
        findings.active.add("ingesloten bestanden")
    if "/XFA" in keys:
        findings.active.add("een XFA-formulier")
    if _resolve(node.get("/Subtype")) in _MULTIMEDIA_SUBTYPES:
        findings.active.add("multimedia")

    kind = _resolve(node.get("/S"))
    if isinstance(kind, NameObject):
        if kind in _FORBIDDEN_ACTIONS:
            findings.active.add(_FORBIDDEN_ACTIONS[kind])
        elif kind == "/URI" and _is_script_uri(node.get("/URI")):
            findings.active.add("een link die script uitvoert")
        elif kind in figure_types:
            findings.figures += 1
            alt = node.get("/Alt") or node.get("/ActualText")
            if not str(alt or "").strip():
                findings.figures_without_alt += 1


def _resolve(value: object) -> object:
    return value.get_object() if isinstance(value, IndirectObject) else value


def _is_script_uri(value: object) -> bool:
    uri = "".join(ch for ch in str(_resolve(value) or "") if ch > " ").lower()
    scheme = _URI_SCHEME_RE.match(uri)
    return scheme is not None and scheme.group(1) in _SCRIPT_URI_SCHEMES
