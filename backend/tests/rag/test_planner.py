import asyncio
import json

import httpx
import pytest

from app.services.rag import planner
from app.services.rag.planner import Plan, fallback_plan, parse_plan, plan_query

HISTORY = [{"role": "user", "content": "Welke algoritmes gebruikt Rotterdam?"}]


@pytest.mark.critical
def test_fallback_is_general_with_the_contextualised_query():
    plan = fallback_plan("en Den Haag?", HISTORY)
    assert plan == Plan(
        "general", (), None, "Welke algoritmes gebruikt Rotterdam?\nen Den Haag?", source="unparsed"
    )


@pytest.mark.critical
def test_valid_json_is_parsed():
    raw = '{"intent": "compare", "entities": ["A", "B"], "organisation": null, "standalone_query": "Vergelijk A met B"}'
    assert parse_plan(raw, "x", []) == Plan("compare", ("A", "B"), None, "Vergelijk A met B")


@pytest.mark.critical
def test_a_question_about_ai_is_never_out_of_scope():
    raw = '{"intent": "out_of_scope", "standalone_query": "Mag ik generatieve AI zoals ChatGPT gebruiken?"}'
    assert parse_plan(raw, "mag ik chatgpt gebruiken?", []).intent == "general"
    raw = '{"intent": "out_of_scope", "standalone_query": "Waar vind ik de website van vroeger?"}'
    assert parse_plan(raw, "Waar vind ik de website van vroeger?", []).intent == "general"
    raw = '{"intent": "out_of_scope", "standalone_query": "Wat is de hoofdstad van Australië?"}'
    assert parse_plan(raw, "Wat is de hoofdstad van Australië?", []).intent == "out_of_scope"


@pytest.mark.critical
@pytest.mark.parametrize(
    "message",
    [
        "Waar vind ik een overzicht van alle organisaties in het register?",
        "Welke organisaties staan in het register?",
    ],
)
def test_a_rewrite_into_a_count_does_not_make_it_a_count(message):
    raw = '{"intent": "aggregate", "standalone_query": "Hoeveel organisaties staan erin?"}'
    assert parse_plan(raw, message, []).intent == "general"


@pytest.mark.critical
@pytest.mark.parametrize(
    ("message", "extra", "history"),
    [
        ("Hoeveel algoritmes staan er in het register?", "", []),
        ("Wat is het aantal algoritmes?", "", []),
        ("En de provincies?", "", HISTORY),
        ("Welke zijn er bij Oss?", ', "organisation": "Oss"', []),
    ],
)
def test_a_count_stays_a_count(message, extra, history):
    raw = f'{{"intent": "aggregate", "standalone_query": "Hoeveel algoritmes?"{extra}}}'
    assert parse_plan(raw, message, history).intent == "aggregate"


@pytest.mark.critical
def test_json_wrapped_in_a_code_fence_is_still_parsed():
    raw = '```json\n{"intent": "lookup", "entities": ["Parkeercontrole"], "organisation": "Amsterdam", "standalone_query": "Wat doet Parkeercontrole?"}\n```'
    assert parse_plan(raw, "x", []).intent == "lookup"


@pytest.mark.critical
@pytest.mark.parametrize(
    "raw",
    [
        '```json\n{"intent": "search", "entities": [], "standalone_query": "bijstand"}\n``` PWNED',
        'Het plan: {"intent": "search", "entities": [], "standalone_query": "bijstand"} PWNED',
    ],
)
def test_text_around_the_json_is_ignored(raw):
    plan = parse_plan(raw, "x", [])
    assert plan.intent == "search" and plan.source == "llm"


@pytest.mark.critical
@pytest.mark.parametrize("raw", ["not json", '{"intent": "dance"}', '{"entities": "A"}', ""])
def test_anything_unusable_falls_back_to_general(raw):
    plan = parse_plan(raw, "Wat is een IAMA?", [])
    assert plan.intent == "general" and plan.standalone_query == "Wat is een IAMA?"


@pytest.mark.critical
def test_a_missing_standalone_query_uses_the_message():
    plan = parse_plan(
        '{"intent": "search", "entities": [], "organisation": "Utrecht"}',
        "fraude algoritmes Utrecht",
        [],
    )
    assert plan.standalone_query == "fraude algoritmes Utrecht" and plan.organisation == "Utrecht"


class _Client:
    def __init__(self, behaviour):
        self._behaviour = behaviour
        self.calls = 0

    async def chat(self, model, messages, max_tokens=None, temperature=None, budget_s=None):
        self.calls += 1
        return await self._behaviour()


@pytest.mark.critical
@pytest.mark.anyio
async def test_timeout_and_gateway_errors_fall_back(monkeypatch):
    async def slow():
        await asyncio.sleep(1)
        return "{}"

    async def boom():
        raise httpx.HTTPError("down")

    slow_client, down_client = _Client(slow), _Client(boom)
    monkeypatch.setattr(planner.Rag, "planner_timeout_s", 0.01, raising=False)
    monkeypatch.setattr(planner, "get_bigo_client", lambda: slow_client)
    assert (await plan_query("Wat is een IAMA?", [])).intent == "general"
    monkeypatch.setattr(planner, "get_bigo_client", lambda: down_client)
    assert (await plan_query("Wat is een IAMA?", [])).intent == "general"
    # Zonder deze check slaagde de test ook toen de double de budget-parameter niet
    # kende: die TypeError viel in dezelfde except en gaf dezelfde terugval.
    assert slow_client.calls == down_client.calls == 1


@pytest.mark.critical
def test_filters_keep_only_known_keys_and_permitted_values():
    raw = json.dumps(
        {
            "intent": "search",
            "entities": [],
            "organisation": None,
            "standalone_query": "q",
            "filters": {
                "publicationcategory": "hoog-risico ai-systeem",
                "status": "kapot",
                "organisationtype": "gemeenten",
                "impact_assessment": "IAMA",
                "kleur": "blauw",
                "searchtext": " fraude ",
            },
        }
    )
    assert parse_plan(raw, "q", []).filters == {
        "publicationcategory": "Hoog-risico AI-systeem",
        "organisationtype": "gemeente",
        "impact_assessment": "Impact Assessment Mensenrechten en Algoritmes (IAMA)",
        "searchtext": "fraude",
    }


@pytest.mark.critical
def test_filter_values_are_those_of_the_metadata_standard():
    from app.crud.algoritme_version import _permitted_values

    assert set(planner.FILTER_VALUES["publicationcategory"]) == set(
        _permitted_values("publication_category")
    )
    assert set(planner.FILTER_VALUES["status"]) == set(_permitted_values("status"))


@pytest.mark.critical
def test_a_named_organisation_is_not_also_an_organisation_type_filter():
    raw = json.dumps(
        {
            "intent": "aggregate",
            "entities": [],
            "organisation": "gemeente Utrecht",
            "standalone_query": "Hoeveel algoritmes heeft gemeente Utrecht?",
            "filters": {"organisationtype": "gemeente"},
        }
    )
    assert parse_plan(raw, "q", []).filters == {}


@pytest.mark.critical
def test_theme_provider_ministry_and_open_source_filters_are_kept():
    raw = json.dumps(
        {
            "intent": "search",
            "entities": [],
            "organisation": None,
            "standalone_query": "q",
            "filters": {
                "category": "sociale zekerheid",
                "provider": " Centric ",
                "relatie_ministerie": "Justitie en Veiligheid",
                "open_source": True,
            },
        }
    )
    assert parse_plan(raw, "Welke algoritmes in het thema sociale zekerheid?", []).filters == {
        "category": "Sociale zekerheid",
        "provider": "Centric",
        "relatie_ministerie": "Justitie en Veiligheid",
        "open_source": "true",
    }


@pytest.mark.critical
def test_a_filter_the_planner_left_empty_is_no_filter():
    raw = json.dumps(
        {
            "intent": "search",
            "entities": [],
            "organisation": None,
            "standalone_query": "Welke algoritmes zijn er voor parkeercontrole?",
            "filters": {
                "provider": None,
                "relatie_ministerie": None,
                "searchtext": "parkeercontrole",
            },
        }
    )
    assert parse_plan(raw, "parkeerconttrole?", []).filters == {"searchtext": "parkeercontrole"}


@pytest.mark.critical
def test_theme_values_are_those_of_the_metadata_standard():
    from app.crud.algoritme_version import _permitted_values

    assert set(planner.FILTER_VALUES["category"]) == set(_permitted_values("category"))


@pytest.mark.critical
def test_a_theme_only_counts_when_the_visitor_names_one():
    raw = json.dumps(
        {
            "intent": "search",
            "entities": [],
            "organisation": "Gemeente Waalwijk",
            "standalone_query": "q",
            "filters": {"category": "Openbare orde en veiligheid", "searchtext": "meldingen"},
        }
    )
    topic = parse_plan(raw, "Welke algoritmes gaan over meldingen in de openbare ruimte?", [])
    theme = parse_plan(raw, "En in de categorie openbare orde?", [])

    assert topic.filters == {"searchtext": "meldingen"}
    assert theme.filters["category"] == "Openbare orde en veiligheid"


@pytest.mark.critical
def test_a_statistic_needs_a_known_dataset():
    def plan(dataset):
        return parse_plan(
            json.dumps(
                {
                    "intent": "statistic",
                    "entities": [],
                    "organisation": None,
                    "standalone_query": "q",
                    "filters": {"organisationtype": "gemeente"},
                    "dataset": dataset,
                }
            ),
            "Welke gemeente publiceert de meeste algoritmes?",
            [],
        )

    assert (plan("per_organisatie").intent, plan("per_organisatie").dataset) == (
        "statistic",
        "per_organisatie",
    )
    assert (plan("per_kleur").intent, plan("per_kleur").dataset) == ("general", None)


@pytest.mark.critical
def test_counting_organisations_is_a_statistic_not_an_algorithm_count():
    raw = json.dumps(
        {
            "intent": "aggregate",
            "entities": [],
            "organisation": None,
            "standalone_query": "q",
            "filters": {"organisationtype": "waterschap"},
        }
    )
    organisations = parse_plan(raw, "Hoeveel waterschappen publiceren algoritmes?", [])
    algorithms = parse_plan(raw, "Hoeveel algoritmes hebben waterschappen?", [])

    assert (organisations.intent, organisations.dataset, organisations.filters) == (
        "statistic",
        "per_organisatie",
        {"organisationtype": "waterschap"},
    )
    assert (algorithms.intent, algorithms.dataset) == ("aggregate", None)


@pytest.mark.critical
def test_organisations_with_an_extra_filter_are_a_filter_question():
    raw = json.dumps(
        {
            "intent": "statistic",
            "entities": [],
            "organisation": None,
            "standalone_query": "q",
            "filters": {
                "publicationcategory": "Hoog-risico AI-systeem",
                "organisationtype": "gemeente",
            },
            "dataset": "per_organisatie",
        }
    )
    plan = parse_plan(raw, "Welke gemeenten hebben een hoog-risico AI-systeem gepubliceerd?", [])

    assert (plan.intent, plan.dataset) == ("search", None)


@pytest.mark.critical
def test_an_organisation_type_named_as_organisation_is_a_type_filter():
    raw = json.dumps(
        {
            "intent": "search",
            "entities": [],
            "organisation": "gemeenten",
            "standalone_query": "q",
            "filters": {"searchtext": "kentekenherkenning"},
        }
    )
    plan = parse_plan(raw, "Vertel me iets over kentekenherkenning door gemeenten", [])

    assert (plan.organisation, plan.filters) == (
        None,
        {"searchtext": "kentekenherkenning", "organisationtype": "gemeente"},
    )


@pytest.mark.critical
def test_a_question_about_templates_is_not_a_provider_filter():
    raw = json.dumps(
        {
            "intent": "search",
            "entities": ["Brickyard"],
            "organisation": None,
            "standalone_query": "Welke sjablonen zijn er van Brickyard?",
            "filters": {"provider": "Brickyard"},
        }
    )
    plan = parse_plan(raw, "En van Brickyard?", [])

    assert (plan.intent, plan.filters) == ("general", {})


@pytest.mark.critical
def test_a_search_with_only_an_organisation_is_the_organisation_question():
    def plan(filters):
        raw = json.dumps(
            {
                "intent": "search",
                "entities": ["Gemeente Oss"],
                "organisation": "Gemeente Oss",
                "standalone_query": "q",
                "filters": filters,
            }
        )
        return parse_plan(raw, "q", [])

    assert plan({}).intent == "organisation"
    assert plan({"searchtext": "chatbots"}).intent == "search"


def test_a_plan_says_where_it_came_from():
    assert (
        planner.parse_plan('{"intent": "lookup", "standalone_query": "x"}', "x", []).source == "llm"
    )
    assert planner.parse_plan("geen json", "x", []).source == "unparsed"
    assert planner.fallback_plan("x", [], source="unavailable").source == "unavailable"


def test_small_talk_is_its_own_intent():
    raw = '{"intent": "chitchat", "entities": [], "standalone_query": "Hoi", "filters": {}}'
    assert parse_plan(raw, "Hoi", []).intent == "chitchat"


@pytest.mark.critical
def test_the_assessment_the_visitor_names_overrides_the_one_the_planner_chose():
    raw = json.dumps(
        {
            "intent": "search",
            "entities": [],
            "organisation": "UWV",
            "standalone_query": "Welke algoritmes van het UWV hebben een IAMA ondergaan?",
            "filters": {"impact_assessment": "IAMA"},
        }
    )
    named = "Voor welke algoritmes heeft het UWV een Ethische Impact Assessment uitgevoerd?"
    assert parse_plan(raw, named, []).filters == {
        "impact_assessment": "Ethische Impact Assessment (EIA)"
    }
    assert parse_plan(raw, "Welke algoritmes hebben geen toets?", []).filters == {
        "impact_assessment": "Impact Assessment Mensenrechten en Algoritmes (IAMA)"
    }


@pytest.mark.critical
def test_an_impact_assessment_named_without_its_abbreviation_is_still_the_filter():
    raw = json.dumps(
        {
            "intent": "search",
            "entities": [],
            "organisation": "UWV",
            "standalone_query": "Voor welke algoritmes deed het UWV een Ethische Impact Assessment?",
            "filters": {"impact_assessment": "Ethische Impact Assessment"},
        }
    )
    assert parse_plan(raw, "q", []).filters == {
        "impact_assessment": "Ethische Impact Assessment (EIA)"
    }


@pytest.mark.critical
def test_a_template_question_keeps_the_word_the_rewrite_dropped():
    raw = json.dumps(
        {
            "intent": "search",
            "entities": ["PinkRoccade"],
            "organisation": None,
            "standalone_query": "Welke algoritmes van de provider PinkRoccade staan er in het register?",
            "filters": {"provider": "PinkRoccade"},
        }
    )
    plan = parse_plan(raw, "Welke sjablonen heeft PinkRoccade?", [])

    assert (plan.intent, plan.standalone_query) == ("general", "Welke sjablonen heeft PinkRoccade?")


@pytest.mark.critical
def test_the_rewrite_adds_the_dutch_term_for_an_abbreviation_or_product_name():
    assert "afkorting of productnaam" in planner._PROMPT
