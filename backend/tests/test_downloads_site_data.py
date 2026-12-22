"""`export_site_data_json` has three separate filtering rules that were
entirely untested: drop the sandbox algorithm, drop organisations that are
not an owner of a published algorithm, and redact `about`/`contact_info` for
organisations that opted out of a public page. Repositories are monkeypatched
directly rather than hitting a real database -- the router only ever calls
`.get_all_published()` / `.get_all()` and reshapes the result.
"""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app import schemas
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.crud.organisation import OrganisationRepository
from app.crud.organisation_details import OrganisationDetailsRepository
from app.domain.enums import Language
from app.main import app
from app.middleware.authorisation.schemas import State
from app.public_rate_limiter import public_limiter


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    # The endpoint is limited to 3/minute; every test in this file shares one
    # TestClient IP, so without a reset the 4th test onward gets a 429 instead
    # of exercising the actual view logic.
    public_limiter.reset()


@pytest.fixture(autouse=True)
def _no_register_data(monkeypatch):
    monkeypatch.setattr(OrganisationRepository, "get_register_data", lambda self: {})


@pytest.fixture(autouse=True)
def _no_publication_history(monkeypatch):
    monkeypatch.setattr(
        AlgoritmeVersionRepository, "get_all_published_first_version", lambda self: []
    )


def algo(owner: str, state: State = State.PUBLISHED) -> schemas.AlgoritmeVersionDB:
    return schemas.AlgoritmeVersionDB(
        algoritme_id=1,
        language=Language.NLD,
        id=1,
        create_dt=datetime(2026, 1, 1),
        state=state,
        lars="00000001",
        owner=owner,
        code=owner,
        org_id=owner,
    )


def org_detail(
    org_id: str,
    show_page: bool,
    about: str = "Over ons",
    contact_info: str = "mail@x.nl",
) -> schemas.OrganisationDetailsDB:
    return schemas.OrganisationDetailsDB(
        organisation_id=1,
        language=Language.NLD,
        name=org_id,
        id=1,
        create_dt=datetime(2026, 1, 1),
        show_page=show_page,
        code=org_id,
        org_id=org_id,
        about=about,
        contact_info=contact_info,
    )


class TestExportSiteDataJson:
    def test_excludes_the_sandbox_algorithm(self, monkeypatch):
        monkeypatch.setattr(
            AlgoritmeVersionRepository,
            "get_all_published",
            lambda self: [algo("sandbox"), algo("real-org")],
        )
        monkeypatch.setattr(OrganisationDetailsRepository, "get_all", lambda self: [])

        response = TestClient(app).get("/api/downloads/site-data/json")

        owners = [a["owner"] for a in response.json()["algoritme_versions"]]
        assert owners == ["real-org"]

    def test_excludes_organisations_not_owning_a_published_algorithm(self, monkeypatch):
        monkeypatch.setattr(
            AlgoritmeVersionRepository,
            "get_all_published",
            lambda self: [algo("published-org")],
        )
        monkeypatch.setattr(
            OrganisationDetailsRepository,
            "get_all",
            lambda self: [
                org_detail("published-org", show_page=True),
                org_detail("unrelated-org", show_page=True),
            ],
        )

        response = TestClient(app).get("/api/downloads/site-data/json")

        org_ids = [o["org_id"] for o in response.json()["organisation_details"]]
        assert org_ids == ["published-org"]

    def test_excludes_the_sandbox_organisation(self, monkeypatch):
        monkeypatch.setattr(
            AlgoritmeVersionRepository,
            "get_all_published",
            lambda self: [algo("sandbox")],
        )
        monkeypatch.setattr(
            OrganisationDetailsRepository,
            "get_all",
            lambda self: [org_detail("sandbox", show_page=True)],
        )

        response = TestClient(app).get("/api/downloads/site-data/json")

        assert response.json()["organisation_details"] == []

    def test_redacts_about_and_contact_info_when_show_page_is_false(self, monkeypatch):
        monkeypatch.setattr(
            AlgoritmeVersionRepository,
            "get_all_published",
            lambda self: [algo("org-a")],
        )
        monkeypatch.setattr(
            OrganisationDetailsRepository,
            "get_all",
            lambda self: [
                org_detail("org-a", show_page=False, about="Geheim", contact_info="geheim@x.nl")
            ],
        )

        response = TestClient(app).get("/api/downloads/site-data/json")

        detail = response.json()["organisation_details"][0]
        assert detail["about"] is None
        assert detail["contact_info"] is None

    def test_keeps_about_and_contact_info_when_show_page_is_true(self, monkeypatch):
        monkeypatch.setattr(
            AlgoritmeVersionRepository,
            "get_all_published",
            lambda self: [algo("org-a")],
        )
        monkeypatch.setattr(
            OrganisationDetailsRepository,
            "get_all",
            lambda self: [
                org_detail("org-a", show_page=True, about="Publiek", contact_info="mail@x.nl")
            ],
        )

        response = TestClient(app).get("/api/downloads/site-data/json")

        detail = response.json()["organisation_details"][0]
        assert detail["about"] == "Publiek"
        assert detail["contact_info"] == "mail@x.nl"

    def test_sets_the_download_filename_header(self, monkeypatch):
        monkeypatch.setattr(AlgoritmeVersionRepository, "get_all_published", lambda self: [])
        monkeypatch.setattr(OrganisationDetailsRepository, "get_all", lambda self: [])

        response = TestClient(app).get("/api/downloads/site-data/json")

        assert response.headers["content-disposition"] == "attachment; filename=pub_data.json"

    def test_includes_every_ancestor_of_a_publishing_organisation(self, monkeypatch):
        monkeypatch.setattr(
            AlgoritmeVersionRepository,
            "get_all_published",
            lambda self: [algo("dienst")],
        )
        monkeypatch.setattr(
            OrganisationDetailsRepository,
            "get_all",
            lambda self: [
                org_detail("dienst", show_page=False),
                org_detail("ministerie", show_page=False),
                org_detail("rijk", show_page=False),
                org_detail("unrelated-org", show_page=False),
            ],
        )
        monkeypatch.setattr(
            OrganisationRepository,
            "get_register_data",
            lambda self: {
                "dienst": schemas.OrganisationRegisterData(parent_id="ministerie"),
                "ministerie": schemas.OrganisationRegisterData(parent_id="rijk"),
                "rijk": schemas.OrganisationRegisterData(),
                "unrelated-org": schemas.OrganisationRegisterData(),
            },
        )

        response = TestClient(app).get("/api/downloads/site-data/json")

        org_ids = {o["org_id"] for o in response.json()["organisation_details"]}
        assert org_ids == {"dienst", "ministerie", "rijk"}

    def test_exports_the_register_data_of_each_organisation(self, monkeypatch):
        monkeypatch.setattr(
            AlgoritmeVersionRepository,
            "get_all_published",
            lambda self: [algo("dienst")],
        )
        monkeypatch.setattr(
            OrganisationDetailsRepository,
            "get_all",
            lambda self: [org_detail("dienst", show_page=True)],
        )
        monkeypatch.setattr(
            OrganisationRepository,
            "get_register_data",
            lambda self: {
                "dienst": schemas.OrganisationRegisterData(
                    type="agentschap",
                    parent_id="ministerie",
                    roo_type="Agentschap",
                    relation_with_ministry="Financiën",
                )
            },
        )

        response = TestClient(app).get("/api/downloads/site-data/json")

        detail = response.json()["organisation_details"][0]
        assert detail["type"] == "agentschap"
        assert detail["parent_id"] == "ministerie"
        assert detail["roo_type"] == "Agentschap"
        assert detail["relation_with_ministry"] == "Financiën"

    def test_exports_when_each_algorithm_was_first_published(self, monkeypatch):
        monkeypatch.setattr(
            AlgoritmeVersionRepository,
            "get_all_published",
            lambda self: [algo("org-a")],
        )
        monkeypatch.setattr(OrganisationDetailsRepository, "get_all", lambda self: [])
        monkeypatch.setattr(
            AlgoritmeVersionRepository,
            "get_all_published_first_version",
            lambda self: [
                schemas.AlgoritmeVersionEarliestPublish(
                    algoritme_id=1,
                    organization="Org A",
                    create_dt=datetime(2023, 5, 17, 9, 30),
                    code="org-a",
                    org_id="org-a",
                )
            ],
        )

        response = TestClient(app).get("/api/downloads/site-data/json")

        exported = response.json()["algoritme_versions"][0]
        assert exported["first_publication_dt"].startswith("2023-05-17T09:30")
        assert "user_id" not in exported
