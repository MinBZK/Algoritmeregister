"""Coverage for app.utils.html — HTML stripping, sanitization, and CMS scraping."""

import pytest

from app.utils.html import (
    get_static_html,
    quill_lists_to_semantic,
    sanitize_html,
    sanitize_string_fields,
    strip_html,
)

# ---------- strip_html -------------------------------------------------------


class TestStripHtml:
    def test_strips_tags_keeps_text(self):
        # lxml joins separate text nodes with " " — collapse whitespace before comparing
        result = " ".join(strip_html("<p>Hello <b>World</b></p>").split())
        assert result == "Hello World"

    def test_returns_value_unchanged_when_empty(self):
        # No-op short-circuit for blank input — must not hit lxml parsing
        assert strip_html("") == ""
        assert strip_html("   ") == "   "

    def test_drops_nested_markup(self):
        result = strip_html("<div><span>a</span><span>b</span></div>")
        # Joined with space, both contents present
        assert "a" in result and "b" in result


# ---------- sanitize_html ----------------------------------------------------


class TestSanitizeHtml:
    def test_strips_disallowed_tags(self):
        result = sanitize_html("<p>safe</p><script>bad()</script>", allowed_tags=["p"])
        assert "safe" in result
        assert "script" not in result.lower()

    def test_keeps_allowed_tags(self):
        result = sanitize_html("<p>safe</p><b>bold</b>", allowed_tags=["p", "b"])
        assert "<p>safe</p>" in result
        assert "<b>bold</b>" in result

    def test_strips_attributes_by_default(self):
        # Existing callers (algorithm-description fields) rely on this: no
        # safe_attrs given means every attribute is stripped, unchanged.
        result = sanitize_html('<a href="https://x">link</a>', allowed_tags=["a"])
        assert "href" not in result
        assert "link" in result

    def test_keeps_explicitly_allowed_attributes(self):
        # AR content needs href/src to survive a save round-trip.
        result = sanitize_html(
            '<a href="https://x" onclick="evil()">link</a>',
            allowed_tags=["a"],
            safe_attrs=["href"],
        )
        assert 'href="https://x"' in result
        assert "onclick" not in result

    @pytest.mark.parametrize("value", ["", "   ", "\n\t"])
    def test_blank_input_returns_empty_string(self, value):
        assert sanitize_html(value, allowed_tags=["p"]) == ""


# ---------- quill_lists_to_semantic ------------------------------------------


@pytest.mark.critical
class TestQuillListsToSemantic:
    def test_bullet_list_becomes_ul(self):
        result = quill_lists_to_semantic(
            '<ol><li data-list="bullet">a</li><li data-list="bullet">b</li></ol>'
        )
        assert result == '<ul><li data-list="bullet">a</li><li data-list="bullet">b</li></ul>'

    def test_ordered_list_stays_ol(self):
        html = '<ol><li data-list="ordered">a</li></ol>'
        assert quill_lists_to_semantic(html) == html

    def test_mixed_list_is_split_in_order(self):
        result = quill_lists_to_semantic(
            '<ol><li data-list="ordered">1</li><li data-list="bullet">a</li>'
            '<li data-list="bullet">b</li><li data-list="ordered">2</li></ol>'
        )
        assert result == (
            '<ol><li data-list="ordered">1</li></ol>'
            '<ul><li data-list="bullet">a</li><li data-list="bullet">b</li></ul>'
            '<ol><li data-list="ordered">2</li></ol>'
        )

    def test_keeps_surrounding_content_and_links(self):
        result = quill_lists_to_semantic(
            '<h2>Documenten</h2><p>Intro</p><ol><li data-list="bullet">Lees de '
            '<a href="/api/media/x.pdf" target="_blank">x (PDF)</a> nu.</li></ol><p>Slot</p>'
        )
        assert result == (
            '<h2>Documenten</h2><p>Intro</p><ul><li data-list="bullet">Lees de '
            '<a href="/api/media/x.pdf" target="_blank">x (PDF)</a> nu.</li></ul><p>Slot</p>'
        )

    def test_text_without_quill_lists_is_untouched(self):
        html = "Tekst <ol><li>a</li></ol> en meer"
        assert quill_lists_to_semantic(html) is html

    def test_sanitized_result_has_ul_without_data_list(self):
        result = sanitize_html(
            quill_lists_to_semantic('<ol><li data-list="bullet">a</li></ol>'),
            allowed_tags=["ul", "ol", "li"],
        )
        assert result == "<ul><li>a</li></ul>"


# ---------- sanitize_string_fields (Pydantic validator) ----------------------


class _FakeFieldInfo:
    def __init__(self, allowed_html_tags=None):
        self.json_schema_extra = (
            {"allowed_html_tags": allowed_html_tags} if allowed_html_tags is not None else None
        )


class _FakeCls:
    """Stand-in for a Pydantic class with `model_fields` mapping."""

    def __init__(self, allowed_tags_by_field: dict):
        self.model_fields = {
            name: _FakeFieldInfo(tags) for name, tags in allowed_tags_by_field.items()
        }


class _FakeInfo:
    """Stand-in for Pydantic's ValidationInfo (only `field_name` is used)."""

    def __init__(self, field_name):
        self.field_name = field_name


# The validator's `info` parameter is typed as ValidationInfo; in tests we
# pass our minimal _FakeInfo. Add a short alias to keep noise out of asserts.
def _call(cls, value, field_name):
    return sanitize_string_fields(cls, value, _FakeInfo(field_name))  # ty:ignore[invalid-argument-type]


class TestSanitizeStringFields:
    def test_non_string_passthrough(self):
        cls = _FakeCls({"any": None})
        # Non-string values must come back unchanged
        assert _call(cls, 42, "any") == 42
        assert _call(cls, None, "any") is None

    def test_empty_string_passthrough(self):
        cls = _FakeCls({"x": None})
        assert _call(cls, "", "x") == ""

    def test_unknown_field_passthrough(self):
        # Validator must not touch fields it doesn't know about
        cls = _FakeCls({"known": ["p"]})
        assert _call(cls, "<b>x</b>", "unknown") == "<b>x</b>"

    def test_no_allowed_tags_strips_html(self):
        cls = _FakeCls({"field": None})  # field exists but no allowed tags
        result = _call(cls, "<p>hi</p>", "field")
        assert "<p>" not in result
        assert "hi" in result

    def test_with_allowed_tags_sanitizes(self):
        cls = _FakeCls({"field": ["p"]})
        result = _call(cls, "<p>ok</p><script>x</script>", "field")
        assert "ok" in result
        assert "script" not in result.lower()


# ---------- get_static_html --------------------------------------------------


class TestGetStaticHtml:
    def test_extracts_scrape_element_divs_by_id(self):
        html = """
        <html><body>
            <div id="a" class="scrape-element">A</div>
            <div id="b" class="scrape-element foo">B</div>
            <div id="ignored">no class</div>
        </body></html>
        """
        result = get_static_html(html)
        # The two scrape-element divs are keyed by their id
        assert "a" in result
        assert "b" in result
        assert "ignored" not in result

    def test_extracts_table_types_pattern(self):
        html = "<div id='table-types-foo'>X</div>"
        result = get_static_html(html)
        assert "table-types-foo" in result

    def test_extracts_kwaliteitsregimes_pattern(self):
        html = "<div id='table-kwaliteitsregimes-bar'>Y</div>"
        result = get_static_html(html)
        assert "table-kwaliteitsregimes-bar" in result

    def test_empty_input_returns_empty_dict(self):
        assert get_static_html("") == {}
