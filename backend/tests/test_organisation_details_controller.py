import datetime

import pytest
from fastapi import HTTPException

from app import schemas
from app.controllers import organisation_details
from app.middleware.authorisation.config._base import Flow
from app.schemas.misc import Language
from app.schemas.organization import OrganisationConfig, OrganisationDB


class _FakeDb:
    def commit(self):
        pass  # satisfies the repositories' __del__, which unconditionally calls commit()


def _org_details_db(**overrides) -> schemas.OrganisationDetailsDB:
    defaults = {
        "id": 1,
        "name": "Testorganisatie",
        "about": "Over ons",
        "contact_info": "info@test.nl",
        "organisation_id": 1,
        "language": Language.NLD,
        "create_dt": datetime.datetime.now(datetime.UTC),
        "show_page": True,
        "code": "test",
        "org_id": "test-org-id",
        "roo_type": None,
    }
    defaults.update(overrides)
    return schemas.OrganisationDetailsDB(**defaults)


def _org_db(org_id: str) -> OrganisationDB:
    return OrganisationDB(
        id=1, code="test", org_id=org_id, show_page=True, flow=Flow.SELF_PUBLISH_TWO
    )


class TestGetOrgPageInfo:
    @pytest.fixture(autouse=True)
    def _stub_hierarchy_lookup(self, monkeypatch):
        monkeypatch.setattr(
            organisation_details.OrganisationRepository,
            "get_hierarchy_paths",
            lambda self, org_ids: {},
        )

    def test_returns_the_shown_details_when_present(self, monkeypatch):
        monkeypatch.setattr(
            organisation_details.AlgoritmeVersionRepository,
            "get_published_by_org_by_lang",
            lambda self, org_id, lang: [],
        )
        monkeypatch.setattr(
            organisation_details.OrganisationDetailsRepository,
            "get_shown_by_org_id_by_lang",
            lambda self, org_id, lang: _org_details_db(),
        )

        result = organisation_details.get_org_page_info(_FakeDb(), "test-org-id", Language.NLD)  # ty:ignore[invalid-argument-type]

        assert result.name == "Testorganisatie"
        assert result.algoritme_versions == []

    def test_falls_back_to_org_config_when_no_details_row_is_shown(self, monkeypatch):
        monkeypatch.setattr(
            organisation_details.AlgoritmeVersionRepository,
            "get_published_by_org_by_lang",
            lambda self, org_id, lang: [],
        )
        monkeypatch.setattr(
            organisation_details.OrganisationDetailsRepository,
            "get_shown_by_org_id_by_lang",
            lambda self, org_id, lang: None,
        )
        monkeypatch.setattr(
            organisation_details.OrganisationDetailsRepository,
            "get_org_configs_by_org_id_by_lang",
            lambda self, org_id, lang: OrganisationConfig(
                name="Config-naam",
                code="c",
                org_id=org_id,
                flow=Flow.SELF_PUBLISH_TWO,
                show_page=False,
                id=1,
            ),
        )

        result = organisation_details.get_org_page_info(_FakeDb(), "test-org-id", Language.NLD)  # ty:ignore[invalid-argument-type]

        assert result.name == "Config-naam"
        assert result.show_page is False

    def test_raises_404_when_neither_details_nor_config_exist(self, monkeypatch):
        monkeypatch.setattr(
            organisation_details.AlgoritmeVersionRepository,
            "get_published_by_org_by_lang",
            lambda self, org_id, lang: [],
        )
        monkeypatch.setattr(
            organisation_details.OrganisationDetailsRepository,
            "get_shown_by_org_id_by_lang",
            lambda self, org_id, lang: None,
        )
        monkeypatch.setattr(
            organisation_details.OrganisationDetailsRepository,
            "get_org_configs_by_org_id_by_lang",
            lambda self, org_id, lang: None,
        )

        with pytest.raises(HTTPException) as exc_info:
            organisation_details.get_org_page_info(_FakeDb(), "does-not-exist", Language.NLD)  # ty:ignore[invalid-argument-type]
        assert exc_info.value.status_code == 404
        assert exc_info.value.detail == "ORG_NOT_FOUND"


class TestGetOrgDetail:
    def test_returns_the_details_for_a_known_org(self, monkeypatch):
        monkeypatch.setattr(
            organisation_details.OrganisationRepository,
            "get_by_org_id",
            lambda self, org_id: _org_db(org_id),
        )
        monkeypatch.setattr(
            organisation_details.OrganisationDetailsRepository,
            "get_by_org_id_by_lang",
            lambda self, org_id, lang: _org_details_db(),
        )

        result = organisation_details.get_org_detail(_FakeDb(), "test-org-id")  # ty:ignore[invalid-argument-type]

        assert result.name == "Testorganisatie"

    def test_raises_404_when_the_org_does_not_exist(self, monkeypatch):
        monkeypatch.setattr(
            organisation_details.OrganisationRepository,
            "get_by_org_id",
            lambda self, org_id: None,
        )

        with pytest.raises(HTTPException) as exc_info:
            organisation_details.get_org_detail(_FakeDb(), "does-not-exist")  # ty:ignore[invalid-argument-type]
        assert exc_info.value.status_code == 404


class TestUpdateOrgDetails:
    def test_updates_about_and_contact_info(self, monkeypatch):
        monkeypatch.setattr(
            organisation_details.OrganisationRepository,
            "get_by_org_id",
            lambda self, org_id: _org_db(org_id),
        )
        monkeypatch.setattr(
            organisation_details.OrganisationDetailsRepository,
            "get_by_org_id_by_lang",
            lambda self, org_id, lang: _org_details_db(about="Oud", contact_info="oud@test.nl"),
        )

        captured: dict = {}

        def fake_update_by_id(self, id, item):
            captured["id"] = id
            captured["item"] = item
            return _org_details_db(about=item.about, contact_info=item.contact_info)

        monkeypatch.setattr(
            organisation_details.OrganisationDetailsRepository,
            "update_by_id",
            fake_update_by_id,
        )

        result = organisation_details.update_org_details(
            _FakeDb(),  # ty:ignore[invalid-argument-type]
            "test-org-id",
            schemas.OrganisationDetailsUpdatable(about="Nieuw", contact_info="nieuw@test.nl"),
        )

        assert captured["id"] == 1
        assert result.about is not None and "Nieuw" in result.about
        assert result.contact_info is not None and "nieuw@test.nl" in result.contact_info

    def test_raises_404_when_the_org_does_not_exist(self, monkeypatch):
        monkeypatch.setattr(
            organisation_details.OrganisationRepository,
            "get_by_org_id",
            lambda self, org_id: None,
        )

        with pytest.raises(HTTPException) as exc_info:
            organisation_details.update_org_details(
                _FakeDb(),  # ty:ignore[invalid-argument-type]
                "does-not-exist",
                schemas.OrganisationDetailsUpdatable(),
            )
        assert exc_info.value.status_code == 404

    def test_raises_404_when_the_org_has_no_existing_details_row(self, monkeypatch):
        monkeypatch.setattr(
            organisation_details.OrganisationRepository,
            "get_by_org_id",
            lambda self, org_id: _org_db(org_id),
        )
        monkeypatch.setattr(
            organisation_details.OrganisationDetailsRepository,
            "get_by_org_id_by_lang",
            lambda self, org_id, lang: None,
        )

        with pytest.raises(HTTPException) as exc_info:
            organisation_details.update_org_details(
                _FakeDb(),  # ty:ignore[invalid-argument-type]
                "test-org-id",
                schemas.OrganisationDetailsUpdatable(),
            )
        assert exc_info.value.status_code == 404
