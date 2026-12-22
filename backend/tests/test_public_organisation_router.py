"""Five of these six endpoints are one-line delegations to `controllers.*`
and were entirely untested. `get_elaborate_organisation` has real logic --
a name-mapping shortcut takes priority over substring search -- also
untested. Controllers/repository are monkeypatched; no real DB needed.
"""

import pytest
from fastapi.testclient import TestClient

from app import controllers, schemas
from app import crud as repositories
from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


class TestDelegatingEndpoints:
    def test_get_some_orgs_overview_delegates_to_the_controller(self, client, monkeypatch):
        expected = schemas.OrganisationQueryResponse(
            results=[],
            total_count=0,
            filter_data=schemas.OrganisationFilterData(organisationtype=[]),
            selected_filters=[],
        )
        monkeypatch.setattr(controllers, "get_orgs_by_query", lambda db, query, language: expected)

        response = client.post(
            "/api/organisation/NLD",
            json={"filters": [], "page": 1, "limit": 10, "search": ""},
        )

        assert response.status_code == 200
        assert response.json() == expected.model_dump()

    def test_get_orgs_count_delegates_to_the_controller(self, client, monkeypatch):
        monkeypatch.setattr(controllers, "get_orgs_count", lambda db, language: 42)

        response = client.get("/api/organisation-count/NLD")

        assert response.status_code == 200
        assert response.json() == 42

    def test_get_org_id_by_org_code_delegates_to_the_controller(self, client, monkeypatch):
        expected = schemas.OrganisationCodeResponse(code="some-code", org_id="abc123")
        monkeypatch.setattr(controllers, "get_org_id_by_org_code", lambda db, org_code: expected)

        response = client.get("/api/organisation/some-code")

        assert response.status_code == 200
        assert response.json() == expected.model_dump()

    def test_get_org_relation_delegates_to_the_controller(self, client, monkeypatch):
        expected = schemas.OrganisationRelationResponse(
            org_id="abc123", hierarchy_path="/abc123", hierarchy=[]
        )
        monkeypatch.setattr(
            controllers,
            "get_org_relation_based_on_org_id",
            lambda db, org_id: expected,
        )

        response = client.get("/api/organisation-relation/abc123")

        assert response.status_code == 200
        assert response.json() == expected.model_dump()

    def test_get_org_child_relation_delegates_to_the_controller(self, client, monkeypatch):
        expected = schemas.OrganisationChildRelationResponse(org_id="abc123", children=[])
        monkeypatch.setattr(
            controllers,
            "get_org_child_relation_based_on_org_id",
            lambda db, language, org_id: expected,
        )

        response = client.get("/api/organisation-child-relation/NLD/abc123")

        assert response.status_code == 200
        assert response.json() == expected.model_dump()


def overview_row(code, name, org_id="org-1", show_page=True, count=1):
    return schemas.OrganisationOverview(
        code=code, count=count, name=name, show_page=show_page, org_id=org_id
    )


class TestGetElaborateOrganisation:
    def test_finds_a_case_insensitive_substring_match(self, client, monkeypatch):
        monkeypatch.setattr(
            repositories.OrganisationRepository,
            "get_overview_by_lang",
            lambda self, lang: [overview_row("kvk", "Kamer van Koophandel")],
        )

        response = client.get("/api/organisation/NLD/koophandel")

        assert response.status_code == 200
        orgs = response.json()["organisations"]
        assert orgs[0]["code"] == "kvk"

    def test_the_name_mapping_shortcut_wins_over_substring_search(self, client, monkeypatch):
        # "ap" is a known abbreviation-mapping entry (Autoriteit Persoonsgegevens)
        # that would not itself substring-match any real organisation name.
        monkeypatch.setattr(
            repositories.OrganisationRepository,
            "get_overview_by_lang",
            lambda self, lang: [
                overview_row("autoriteit-persoonsgegevens", "Autoriteit Persoonsgegevens")
            ],
        )

        response = client.get("/api/organisation/NLD/ap")

        assert response.status_code == 200
        orgs = response.json()["organisations"]
        assert orgs[0]["name"] == "Autoriteit Persoonsgegevens"
        assert orgs[0]["code"] == "autoriteit-persoonsgegevens"

    def test_returns_none_when_nothing_matches(self, client, monkeypatch):
        monkeypatch.setattr(
            repositories.OrganisationRepository,
            "get_overview_by_lang",
            lambda self, lang: [overview_row("kvk", "Kamer van Koophandel")],
        )

        response = client.get("/api/organisation/NLD/does-not-exist-anywhere")

        assert response.status_code == 200
        assert response.json() is None

    def test_skips_organisations_without_a_name(self, client, monkeypatch):
        # `if result.name and ...` -- a None name must not crash the
        # case-insensitive substring check.
        monkeypatch.setattr(
            repositories.OrganisationRepository,
            "get_overview_by_lang",
            lambda self, lang: [overview_row("nameless", None)],
        )

        response = client.get("/api/organisation/NLD/anything")

        assert response.status_code == 200
        assert response.json() is None
