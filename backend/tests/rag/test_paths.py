import pytest

from app.services.rag import paths


@pytest.mark.critical
@pytest.mark.parametrize(
    ("builder", "arg", "expected"),
    [
        (paths.ak_page_path, "/rollen/projectleider", "/nl/algoritmekader/rollen/projectleider"),
        (paths.ak_page_path, "/index", "/nl/algoritmekader"),
        (paths.publication_path, "L12345", "/nl/algoritme/L12345"),
        (paths.organisation_path, "gm0363", "/nl/organisatie/gm0363"),
        (paths.ar_content_path, "Footer: Over", "/nl/footer/over"),
        (paths.ar_content_path, "onbekende groep", "/nl"),
    ],
)
def test_every_builder_yields_a_public_nl_path(builder, arg, expected):
    assert builder(arg) == expected


@pytest.mark.critical
def test_glossary_path_uses_the_shared_anchor():
    assert paths.glossary_path("Awb", 87) == "/nl/algoritmekader/woordenlijst#awb-87"


@pytest.mark.critical
def test_overview_path_filters_on_organisation_when_given():
    assert paths.overview_path() == "/nl/algoritme"
    assert paths.overview_path("gm0363") == "/nl/algoritme?organisation=gm0363"
    assert paths.overview_path("gm0363", {"publicationcategory": "Hoog-risico AI-systeem"}) == (
        "/nl/algoritme?organisation=gm0363&publicationcategory=Hoog-risico%20AI-systeem"
    )
