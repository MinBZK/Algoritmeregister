import pytest

from app.services.rag.chunking import build_glossary_chunk, build_page_chunks, to_plain_text


class FakePage:
    path = "/voldoen-aan-wetten-en-regels/vereisten/avg-10"
    page_type = "VEREISTE"


class FakeRevision:
    def __init__(self, **kwargs):
        defaults = {
            "title": "Besluiten zijn niet volledig geautomatiseerd",
            "summary": None,
            "toelichting": None,
            "body": None,
        }
        defaults.update(kwargs)
        for key, value in defaults.items():
            setattr(self, key, value)


def chunks(revision, **kwargs):
    return build_page_chunks(
        FakePage(),
        revision,
        kwargs.get("term_labels", []),
        kwargs.get("sources", []),
    )


@pytest.mark.critical
def test_markdown_links_are_reduced_to_their_text():
    assert to_plain_text("Zie [de AI-verordening](https://eur-lex.europa.eu/x) hierover.") == (
        "Zie de AI-verordening hierover."
    )


@pytest.mark.critical
def test_admonition_markers_are_replaced_by_their_title():
    assert to_plain_text('!!! tip "Let op"\n    De termijn is 6 weken.') == (
        "Let op\nDe termijn is 6 weken."
    )


@pytest.mark.critical
def test_raw_html_tags_are_stripped_but_their_text_survives():
    assert to_plain_text('<p style="margin: 0;">Belangrijk</p>') == "Belangrijk"


@pytest.mark.critical
def test_table_rows_survive_because_they_are_content():
    assert "Doelgroep" in to_plain_text("| Doelgroep | Informeer over |\n| --- | --- |")


@pytest.mark.critical
def test_summary_chunk_is_first_and_carries_identity_and_axes():
    result = chunks(
        FakeRevision(summary="Korte samenvatting."),
        term_labels=["ontwerp", "projectleider"],
        sources=["AVG: art. 22"],
    )

    assert result[0].field == "summary"
    assert result[0].chunk_index == 0
    body = result[0].content
    assert "Besluiten zijn niet volledig geautomatiseerd" in body
    assert "VEREISTE" in body
    assert "ontwerp" in body and "projectleider" in body
    assert "AVG: art. 22" in body
    assert "Korte samenvatting." in body


@pytest.mark.critical
def test_toelichting_is_its_own_chunk_prefixed_with_the_title():
    result = chunks(FakeRevision(toelichting="Betrokkenen hebben het recht om..."))

    toelichting = next(c for c in result if c.field == "toelichting")
    assert toelichting.content.startswith("Besluiten zijn niet volledig geautomatiseerd\n")
    assert "Betrokkenen hebben het recht" in toelichting.content


@pytest.mark.critical
def test_a_markdown_heading_always_starts_a_new_body_chunk():
    body = "Inleidende alinea.\n\n## Wanneer geldt dit\n\nAls het besluit rechtsgevolgen heeft."
    result = chunks(FakeRevision(body=body))

    body_chunks = [c for c in result if c.field == "body"]
    assert len(body_chunks) == 2
    assert "Inleidende alinea." in body_chunks[0].content
    assert "Wanneer geldt dit" in body_chunks[1].content
    assert [c.chunk_index for c in body_chunks] == [0, 1]


@pytest.mark.critical
def test_every_body_chunk_carries_the_page_title_for_context():
    result = chunks(FakeRevision(body="Alinea een.\n\n## Kop\n\nAlinea twee."))

    for chunk in (c for c in result if c.field == "body"):
        assert chunk.content.startswith("Besluiten zijn niet volledig geautomatiseerd\n")


@pytest.mark.critical
def test_an_oversized_section_is_windowed_with_overlap():
    result = build_page_chunks(
        FakePage(), FakeRevision(body="a" * 2500), [], [], chunk_size=1000, chunk_overlap=200
    )

    body_chunks = [c for c in result if c.field == "body"]
    assert len(body_chunks) > 1
    assert [c.chunk_index for c in body_chunks] == list(range(len(body_chunks)))


@pytest.mark.critical
def test_a_long_list_is_split_between_items_not_inside_one():
    items = [f"* aia-{n:02d} Hoog-risico-AI-systemen voldoen aan vereiste {n}" for n in range(40)]
    body = "## Aanbieder\n\n" + "\n".join(items)
    result = build_page_chunks(FakePage(), FakeRevision(body=body), [], [], chunk_size=1000)

    body_chunks = [c for c in result if c.field == "body"]
    assert len(body_chunks) > 1
    lines = [line for c in body_chunks for line in c.content.split("\n")]
    assert [line for line in lines if line.startswith("* ")] == items


@pytest.mark.critical
def test_a_continuation_chunk_names_the_section_it_belongs_to():
    items = "\n".join(f"* Vereiste nummer {n} met een toelichtende zin erbij" for n in range(40))
    body = f"## 2 december 2027\n\nIntro.\n\n## Gebruiksverantwoordelijke\n\n{items}"
    result = build_page_chunks(FakePage(), FakeRevision(body=body), [], [], chunk_size=1000)

    body_chunks = [c for c in result if c.field == "body"]
    continuation = body_chunks[-1]
    assert continuation.content.startswith(
        "Besluiten zijn niet volledig geautomatiseerd\n## Gebruiksverantwoordelijke\n* "
    )


@pytest.mark.critical
def test_empty_and_whitespace_fields_produce_no_chunk():
    result = chunks(FakeRevision(body="   ", toelichting=""))

    assert {c.field for c in result} == {"summary"}


@pytest.mark.critical
def test_a_glossary_term_becomes_one_definition_chunk():
    chunk = build_glossary_chunk("aanbieder", "Een natuurlijke of rechtspersoon die...")

    assert chunk.field == "definition"
    assert chunk.chunk_index == 0
    assert chunk.content == "aanbieder: Een natuurlijke of rechtspersoon die..."
