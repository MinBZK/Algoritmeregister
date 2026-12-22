from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    BooleanObject,
    DictionaryObject,
    NameObject,
    TextStringObject,
)

from app.domain.errors import EntityValidationError
from app.services.pdf_check import BOOKMARKS_FROM_PAGES, check_pdf

pytestmark = pytest.mark.critical


def _name(value: str) -> NameObject:
    return NameObject(value)


def _action(kind: str, **extra) -> DictionaryObject:
    action = DictionaryObject({_name("/S"): _name(kind)})
    for key, value in extra.items():
        action[_name(f"/{key}")] = value
    return action


def make_pdf(
    *,
    title: str | None = "Handleiding testdocument",
    lang: str | None = "nl-NL",
    tagged: bool = True,
    figures: tuple[str | None, ...] = ("Stroomschema van de aanlevering",),
    role_map: dict[str, str] | None = None,
    figure_type: str = "/Figure",
    open_action: DictionaryObject | None = None,
    link: DictionaryObject | None = None,
    javascript: bool = False,
    attachment: bool = False,
    xfa: bool = False,
    password: str | None = None,
    display_doc_title: bool = True,
    pages: int = 1,
    bookmarks: bool = False,
    root_entries: dict[str, object] | None = None,
) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    for _ in range(pages - 1):
        writer.add_blank_page(width=200, height=200)
    if title is not None:
        writer.add_metadata({"/Title": title})
    if display_doc_title:
        writer.create_viewer_preferences()[_name("/DisplayDocTitle")] = BooleanObject(True)
    if bookmarks:
        writer.add_outline_item("Inleiding", 0)

    root = writer.root_object
    if lang is not None:
        root[_name("/Lang")] = TextStringObject(lang)
    if tagged:
        root[_name("/MarkInfo")] = DictionaryObject({_name("/Marked"): BooleanObject(True)})
        elements = ArrayObject()
        for alt in figures:
            element = DictionaryObject(
                {_name("/Type"): _name("/StructElem"), _name("/S"): _name(figure_type)}
            )
            if alt is not None:
                element[_name("/Alt")] = TextStringObject(alt)
            elements.append(writer._add_object(element))
        tree = DictionaryObject({_name("/Type"): _name("/StructTreeRoot"), _name("/K"): elements})
        if role_map:
            tree[_name("/RoleMap")] = DictionaryObject(
                {_name(custom): _name(standard) for custom, standard in role_map.items()}
            )
        root[_name("/StructTreeRoot")] = writer._add_object(tree)
    if open_action is not None:
        root[_name("/OpenAction")] = open_action
    if link is not None:
        annotation = DictionaryObject(
            {
                _name("/Type"): _name("/Annot"),
                _name("/Subtype"): _name("/Link"),
                _name("/A"): link,
            }
        )
        page[_name("/Annots")] = ArrayObject([writer._add_object(annotation)])
    if javascript:
        script = _action("/JavaScript", JS=TextStringObject("app.alert('hallo');"))
        root[_name("/Names")] = DictionaryObject(
            {
                _name("/JavaScript"): DictionaryObject(
                    {
                        _name("/Names"): ArrayObject(
                            [TextStringObject("start"), writer._add_object(script)]
                        )
                    }
                )
            }
        )
    if attachment:
        writer.add_attachment("geheim.txt", b"inhoud")
    if xfa:
        root[_name("/AcroForm")] = DictionaryObject(
            {_name("/Fields"): ArrayObject(), _name("/XFA"): TextStringObject("<xdp/>")}
        )
    for key, value in (root_entries or {}).items():
        root[_name(key)] = value
    if password:
        writer.encrypt(password)

    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def _problems(body: bytes) -> str:
    with pytest.raises(EntityValidationError) as exc:
        check_pdf(body)
    return exc.value.message


class TestAccessiblePdf:
    def test_passes_and_reports_title_and_page_count(self):
        report = check_pdf(make_pdf())

        assert report.title == "Handleiding testdocument"
        assert report.page_count == 1

    def test_title_is_trimmed(self):
        assert check_pdf(make_pdf(title="Handreiking - Versie 1.3\r")).title == (
            "Handreiking - Versie 1.3"
        )

    def test_pdf_without_figures_passes(self):
        assert check_pdf(make_pdf(figures=())).title

    def test_short_pdf_needs_no_bookmarks(self):
        assert check_pdf(make_pdf(pages=BOOKMARKS_FROM_PAGES - 1)).page_count == 4

    def test_long_pdf_with_bookmarks_passes(self):
        report = check_pdf(make_pdf(pages=BOOKMARKS_FROM_PAGES, bookmarks=True))

        assert report.page_count == BOOKMARKS_FROM_PAGES

    @pytest.mark.parametrize(
        "action",
        [
            _action("/GoTo", D=ArrayObject([NameObject("/Fit")])),
            _action("/URI", URI=TextStringObject("https://algoritmes.overheid.nl")),
            _action("/URI", URI=TextStringObject("mailto:algoritmeregister@minbzk.nl")),
            _action("/URI", URI=TextStringObject("file:///H:/Outlook/Algoritmes.pleio.nl")),
        ],
    )
    def test_harmless_actions_from_real_exports_are_allowed(self, action):
        check_pdf(make_pdf(open_action=action, link=action))


class TestBlockedAsUnsafe:
    @pytest.mark.parametrize(
        ("kwargs", "reason"),
        [
            ({"javascript": True}, "JavaScript"),
            ({"open_action": _action("/JavaScript", JS=TextStringObject("x"))}, "JavaScript"),
            ({"link": _action("/Launch")}, "ander programma"),
            ({"link": _action("/SubmitForm")}, "gegevens verstuurt"),
            ({"link": _action("/ImportData")}, "gegevens ophaalt"),
            ({"link": _action("/GoToR")}, "ander pdf-bestand"),
            ({"link": _action("/URI", URI=TextStringObject("javascript:alert(1)"))}, "script"),
            ({"link": _action("/URI", URI=TextStringObject(" JaVa\tScript:x"))}, "script"),
            ({"attachment": True}, "ingesloten bestanden"),
            ({"xfa": True}, "XFA"),
        ],
    )
    def test_active_content_is_refused(self, kwargs, reason):
        assert reason in _problems(make_pdf(**kwargs))

    def test_encrypted_pdf_is_refused(self):
        assert "versleuteld" in _problems(make_pdf(password="geheim"))

    def test_bytes_that_are_not_a_pdf_are_refused(self):
        assert "geen pdf" in _problems(b"<html><script>alert(1)</script></html>")

    def test_a_broken_pdf_is_refused(self):
        assert "niet worden gelezen" in _problems(b"%PDF-1.7\n" + b"\x00" * 200)


class TestBlockedAsInaccessible:
    def test_untagged(self):
        assert "niet getagd" in _problems(make_pdf(tagged=False))

    def test_no_language(self):
        assert "geen taal" in _problems(make_pdf(lang=None))

    def test_no_title(self):
        assert "geen documenttitel" in _problems(make_pdf(title=None))

    def test_blank_title(self):
        assert "geen documenttitel" in _problems(make_pdf(title="   "))

    def test_viewer_shows_file_name_instead_of_title(self):
        assert "bestandsnaam in plaats van de documenttitel" in _problems(
            make_pdf(display_doc_title=False)
        )

    def test_long_pdf_without_bookmarks(self):
        assert "geen bladwijzers" in _problems(make_pdf(pages=BOOKMARKS_FROM_PAGES))

    def test_single_figure_without_alt(self):
        assert "De afbeelding in de pdf heeft geen alt-tekst." in _problems(
            make_pdf(figures=(None,))
        )

    def test_counts_figures_without_alt(self):
        assert "1 van de 2 afbeeldingen heeft geen alt-tekst." in _problems(
            make_pdf(figures=("Grafiek", None))
        )
        assert "2 van de 3 afbeeldingen hebben geen alt-tekst." in _problems(
            make_pdf(figures=("Grafiek", None, "  "))
        )

    @pytest.mark.parametrize(
        "root_entries",
        [
            {"/MarkInfo": BooleanObject(True)},
            {"/MarkInfo": ArrayObject()},
            {"/StructTreeRoot": BooleanObject(True)},
        ],
    )
    def test_malformed_tagging_is_reported_as_untagged(self, root_entries):
        assert "niet getagd" in _problems(make_pdf(root_entries=root_entries))

    def test_malformed_role_map_does_not_break_the_check(self):
        tree = DictionaryObject(
            {
                _name("/Type"): _name("/StructTreeRoot"),
                _name("/RoleMap"): ArrayObject([_name("/Plaatje")]),
            }
        )

        check_pdf(make_pdf(figures=(), root_entries={"/StructTreeRoot": tree}))

    def test_role_mapped_figure_is_checked_too(self):
        body = make_pdf(figures=(None,), figure_type="/Plaatje", role_map={"/Plaatje": "/Figure"})

        assert "geen alt-tekst" in _problems(body)

    def test_every_problem_is_listed_at_once(self):
        message = _problems(make_pdf(title=None, lang=None, javascript=True))

        assert message.startswith("Deze pdf kan niet worden geüpload:")
        assert message.count("\n- ") == 3
