"""`word_download.py::insert_rich_text_field` (Cognitive Complexity 24, SonarQube
`python:S3776`) had no direct test -- only the higher-level docx-generation tests in
`test_word_download.py`, none of which exercise HTML with lists/line-breaks/nested
tags. Refactored the per-tag-type handling out into `_insert_block_tag` (div/p) and
`_insert_list_item_tag` (li), and the top-level `if isinstance(tag, Tag): <chain>`
into a `continue`-guard-clause + unnested chain. These tests use a real
`docx.Document()` and inspect the resulting paragraphs -- python-docx objects are
cheap and exercising the real add_paragraph()/style machinery is more representative
than mocking it.
"""

from docx import Document

from app.controllers.word_download import insert_rich_text_field


def paragraph_texts(doc) -> list[str]:
    return [p.text for p in doc.paragraphs]


def paragraph_styles(doc) -> list[str]:
    return [p.style.name for p in doc.paragraphs]


class TestPlainText:
    def test_a_bare_paragraph_becomes_one_paragraph(self):
        doc = insert_rich_text_field(Document(), "<p>Hallo wereld</p>")
        assert paragraph_texts(doc) == ["Hallo wereld"]

    def test_a_div_becomes_one_paragraph(self):
        doc = insert_rich_text_field(Document(), "<div>Hallo wereld</div>")
        assert paragraph_texts(doc) == ["Hallo wereld"]

    def test_an_empty_paragraph_adds_nothing(self):
        doc = insert_rich_text_field(Document(), "<p></p>")
        assert paragraph_texts(doc) == []

    def test_multiple_top_level_paragraphs_each_become_their_own_paragraph(self):
        doc = insert_rich_text_field(Document(), "<p>Eerste</p><p>Tweede</p>")
        assert paragraph_texts(doc) == ["Eerste", "Tweede"]


class TestNestedBlockTags:
    def test_a_p_nested_inside_a_div_is_not_duplicated(self):
        # The outer <div> is skipped (it contains a <p>); the inner <p> gets its
        # own paragraph on its own iteration over soup.descendants.
        doc = insert_rich_text_field(Document(), "<div><p>Binnen</p></div>")
        assert paragraph_texts(doc) == ["Binnen"]


class TestLists:
    def test_an_unordered_list_uses_the_list_bullet_style(self):
        doc = insert_rich_text_field(Document(), "<ul><li>Een</li><li>Twee</li></ul>")
        assert paragraph_texts(doc) == ["Een", "Twee"]
        assert paragraph_styles(doc) == ["List Bullet", "List Bullet"]

    def test_an_ordered_list_uses_the_list_number_style(self):
        doc = insert_rich_text_field(Document(), "<ol><li>Een</li><li>Twee</li></ol>")
        assert paragraph_styles(doc) == ["List Number", "List Number"]

    def test_a_list_item_outside_any_list_is_dropped(self):
        # No preceding <ul>/<ol> means current_key_type is still None, and the
        # original code only adds the paragraph when a style is set.
        doc = insert_rich_text_field(Document(), "<li>Zwevend</li>")
        assert paragraph_texts(doc) == []

    def test_a_second_list_switches_style_for_later_items(self):
        doc = insert_rich_text_field(Document(), "<ul><li>Bullet</li></ul><ol><li>Nummer</li></ol>")
        assert paragraph_texts(doc) == ["Bullet", "Nummer"]
        assert paragraph_styles(doc) == ["List Bullet", "List Number"]


class TestLineBreaks:
    def test_a_line_break_adds_an_empty_paragraph(self):
        doc = insert_rich_text_field(Document(), "<p>Eerste</p><br><p>Tweede</p>")
        assert paragraph_texts(doc) == ["Eerste", "", "Tweede"]


class TestMixedContent:
    def test_paragraphs_and_a_list_together_in_document_order(self):
        html = "<p>Inleiding</p><ul><li>Punt een</li><li>Punt twee</li></ul><p>Slot</p>"
        doc = insert_rich_text_field(Document(), html)
        assert paragraph_texts(doc) == ["Inleiding", "Punt een", "Punt twee", "Slot"]
        assert paragraph_styles(doc) == [
            "Normal",
            "List Bullet",
            "List Bullet",
            "Normal",
        ]

    def test_plain_text_with_no_tags_at_all_adds_nothing(self):
        # No Tag descendants at all -- soup.descendants yields only a NavigableString.
        doc = insert_rich_text_field(Document(), "Kale tekst zonder tags")
        assert paragraph_texts(doc) == []
