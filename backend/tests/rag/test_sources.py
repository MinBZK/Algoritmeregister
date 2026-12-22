from types import SimpleNamespace

import pytest

from app.services.rag import sources
from app.services.rag.chunking import SourceChunk


def _version(**overrides):
    base = {
        "name": "Parkeercontrole",
        "organization": "Gemeente Amsterdam",
        "status": "In gebruik",
        "category": "Parkeren",
        "type": "Regelgebaseerd",
        "description_short": "Scant kentekens.",
        "goal": "Betere handhaving.",
        "impact": None,
        "proportionality": "Beperkte inbreuk.",
        "decision_making_process": None,
        "lawful_basis": None,
        "iama_description": None,
        "dpia_description": None,
        "publication_category": None,
        "provider": None,
        "begin_date": None,
        "end_date": None,
        "source_data": None,
        "methods_and_models": None,
        "human_intervention": None,
        "risks": None,
        "impacttoetsen": None,
    }
    return SimpleNamespace(**{**base, **overrides})


@pytest.mark.critical
def test_publication_chunks_skip_empty_fields_and_carry_templated_context():
    chunks = sources.publication_chunks(_version(), chunk_size=1000, chunk_overlap=200)
    fields = [c.chunk.field for c in chunks]
    assert fields == ["description_short", "goal", "proportionality"]
    goal = next(c for c in chunks if c.chunk.field == "goal")
    assert goal.context == (
        "Algoritme «Parkeercontrole» van Gemeente Amsterdam (In gebruik, Parkeren). Veld: Doel."
    )
    assert goal.chunk.content == "Betere handhaving."


@pytest.mark.critical
def test_long_fields_are_split_with_running_chunk_index():
    chunks = sources.publication_chunks(
        _version(goal="alinea\n\n" * 400), chunk_size=500, chunk_overlap=50
    )
    goal_indexes = [c.chunk.chunk_index for c in chunks if c.chunk.field == "goal"]
    assert goal_indexes == list(range(len(goal_indexes)))
    assert len(goal_indexes) > 1


@pytest.mark.critical
def test_the_fields_standard_1_0_actually_fills_become_chunks():
    """Standaard 1.0 kent impact, besluitvorming, IAMA en DPIA niet meer: die
    velden zijn leeg in elke publicatie. Wat een bezoeker vraagt -- welke
    gegevens, hoe werkt het, grijpt een mens in, welke risico's -- staat in de
    velden die 1.0 wel vult, en die stonden niet in de index."""
    chunks = sources.publication_chunks(
        _version(
            source_data="Kentekens uit ANPR-camera's.",
            methods_and_models="Regelgebaseerd.",
            human_intervention="Een boa beoordeelt de foto.",
            risks="Onterechte overtredingen.",
            impacttoetsen="DPIA uitgevoerd in 2023.",
        ),
        chunk_size=1000,
        chunk_overlap=200,
    )
    fields = [c.chunk.field for c in chunks]

    assert fields == [
        "description_short",
        "goal",
        "proportionality",
        "source_data",
        "methods_and_models",
        "human_intervention",
        "risks",
        "impacttoetsen",
    ]
    risks = next(c for c in chunks if c.chunk.field == "risks")
    assert risks.context.endswith("Veld: Risico's.")


@pytest.mark.critical
def test_the_card_names_the_registers_own_classification_and_leaves_empty_fields_out():
    """De kaart is wat de assistent van een algoritme weet zonder zijn chunks.
    Zonder publicatiecategorie kon hij 'is X een hoog-risico AI-systeem?' niet
    beantwoorden, en 'Type: .' stond in elke kaart van de index."""
    card = sources.publication_card(
        _version(
            type=None,
            publication_category="Hoog-risico AI-systeem",
            provider="Brickyard",
            begin_date="2022-07",
        )
    )

    assert "Publicatiecategorie: Hoog-risico AI-systeem." in card
    assert "Leverancier: Brickyard." in card and "In gebruik sinds: 2022-07." in card
    assert "Type:" not in card


@pytest.mark.critical
def test_array_columns_are_read_as_text_in_card_and_context():
    """Oudere standaarden schreven lijstkolommen als Postgres-array; letterlijk
    overgenomen kwam '{"Openbare orde en veiligheid"}' in kaart en context."""
    version = _version(category='{"Openbare orde en veiligheid","Werk en inkomen"}')

    card = sources.publication_card(version)
    context = sources.publication_context(version, "goal")

    assert "Categorie: Openbare orde en veiligheid, Werk en inkomen." in card
    assert "{" not in card and '"' not in card
    assert "(In gebruik, Openbare orde en veiligheid, Werk en inkomen)" in context


@pytest.mark.critical
def test_publication_card_truncates_the_goal():
    card = sources.publication_card(_version(goal="x" * 2000))
    assert card.startswith(
        "Algoritme «Parkeercontrole» van Gemeente Amsterdam. Status: In gebruik."
    )
    assert "Doel: " + "x" * 600 in card and "x" * 601 not in card


@pytest.mark.critical
def test_publication_record_lists_labelled_fields_only_when_present():
    record = sources.publication_record(
        _version(human_intervention="Een boa beoordeelt de foto.", provider="Brickyard")
    )
    assert "Naam: Parkeercontrole" in record and "Organisatie: Gemeente Amsterdam" in record
    assert "Proportionaliteit: Beperkte inbreuk." in record
    assert "Menselijke tussenkomst: Een boa beoordeelt de foto." in record
    # De kaart is proza met punten, het record een regel per veld.
    assert "Leverancier: Brickyard" in record
    assert "Impact:" not in record


@pytest.mark.critical
def test_publication_record_names_the_fields_the_organisation_left_empty():
    """Zonder deze regel bestaat een leeg veld niet voor de assistent en wordt
    "welke gegevens gebruikt dit algoritme?" een algemene weigering, terwijl het
    antwoord is dat de organisatie het veld niet heeft ingevuld."""
    record = sources.publication_record(_version(source_data=None, impact="nvt"))

    leeg = record.rsplit("Niet ingevuld door de organisatie: ", 1)[1]
    assert "Gegevens" in leeg
    # Een veld dat is ingevuld met "nvt" zegt net zo weinig als een leeg veld.
    assert "Impact" in leeg
    assert "Proportionaliteit" not in leeg


@pytest.mark.critical
def test_organisation_card_omits_alias_when_missing():
    org = SimpleNamespace(official_name="Belastingdienst", alternative_name=None, type="ZBO")
    assert sources.organisation_card(org) == "Organisatie Belastingdienst (ZBO)."
    org.alternative_name = "BD"
    assert sources.organisation_card(org).endswith("Ook bekend als: BD.")


@pytest.mark.critical
def test_sjabloon_context_names_supplier_and_field():
    template = SimpleNamespace(
        name="eDiensten",
        description_short="Digitale loketten.",
        goal=None,
        impacttoetsen=None,
        proportionality=None,
        lawful_basis=None,
        iama_description=None,
        risks=None,
        human_intervention=None,
        methods_and_models=None,
    )
    chunks = sources.sjabloon_chunks("Centric", template, 1000, 200)
    assert chunks[0].context == "Sjabloon «eDiensten» van leverancier Centric. Veld: Samenvatting."


@pytest.mark.critical
def test_ar_content_strips_html_before_chunking():
    body = "<p>Hallo <b>daar</b>, dit is een pagina met echte inhoud erop.</p>"
    chunks = sources.ar_content_chunks(
        "Over het Algoritmeregister", "content", body, True, 1000, 200
    )
    assert chunks == [
        SourceChunk(
            sources.Chunk("content", 0, "Hallo daar, dit is een pagina met echte inhoud erop."),
            "Pagina «Over het Algoritmeregister» op de website van het Algoritmeregister.",
        )
    ]


def test_a_cms_entry_that_is_only_a_button_label_is_not_indexed():
    """Het CMS bevat ook knoplabels; als pagina geindexeerd zijn dat bronnen
    zonder antwoord die bij een korte vraag bovenaan kunnen komen."""
    assert (
        sources.ar_content_chunks("language-disclaimer", "content", "Sluiten", False, 1000, 200)
        == []
    )


def test_a_field_filled_in_with_nvt_is_not_indexed():
    """Anders levert het een bron op waarvan het hele antwoord "nvt" is."""
    assert sources._says_nothing("nvt")
    assert sources._says_nothing("N.v.t.")
    assert not sources._says_nothing("Wegenverkeerswet 1994")


@pytest.mark.critical
def test_embed_text_joins_context_and_content():
    item = SourceChunk(sources.Chunk("goal", 0, "inhoud"), "context")
    assert sources.embed_text(item) == "context\ninhoud"


@pytest.mark.critical
def test_a_faq_answer_carries_its_question():
    bodies = {
        "question10": "Wat doe ik bij onduidelijke informatie?",
        "answer10": "Vraag het de organisatie.",
        "pageTitle": "Veelgestelde vragen",
    }
    assert sources.faq_pairs(bodies) == {
        "answer10": "Wat doe ik bij onduidelijke informatie?\nVraag het de organisatie.",
        "pageTitle": "Veelgestelde vragen",
    }


@pytest.mark.critical
def test_title_fields_become_the_page_title_not_chunks():
    title, bodies = sources.page_fields(
        "Footer: Privacyverklaring",
        {"pageTitle": "Privacy", "content": "Je privacy is belangrijk."},
    )
    assert (title, bodies) == ("Privacy", {"content": "Je privacy is belangrijk."})
    assert sources.page_fields("Zoekbalk", {"hint": "Zoek"}) == ("Zoekbalk", {"hint": "Zoek"})


def test_a_chunk_knows_which_dated_section_it_belongs_to():
    """Op de releasenotes staat de datum in een <h2>. Zonder die kop in de context
    wist een stuk halverwege de pagina niet van wanneer het was, en las het model
    de eerste de beste datum als de nieuwste."""
    body = (
        "<h1>Releasenotes</h1>"
        "<h2>20 augustus 2026</h2><h3>Voor bezoekers:</h3>"
        f"<p>{'nieuw ' * 200}</p>"
        "<h2>Oktober 2023</h2><h3>Voor redacteurs:</h3>"
        f"<p>{'oud ' * 200}</p>"
    )
    chunks = sources.ar_content_chunks("Releasenotes", "content", body, True, 1000, 200)

    recent = next(c for c in chunks if "nieuw" in c.chunk.content)
    older = next(c for c in chunks if "oud" in c.chunk.content)
    assert "20 augustus 2026 > Voor bezoekers:" in recent.context
    assert "Oktober 2023 > Voor redacteurs:" in older.context
    # De paginatitel staat al in de context; als h1 hoort hij niet in het pad.
    assert "Releasenotes > 20 augustus" not in recent.context
