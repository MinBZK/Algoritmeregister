import datetime
import json

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select

from app import controllers, models, schemas
from app.core.org_type_mapping import org_type_mapping
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.schemas import Role
from app.middleware.middleware import get_db
from app.schemas.misc import Language, OrgType, PreComputedValues
from app.services.keycloak import KeycloakUser
from app.utils.logger import get_logger

"""Test all controllers"""

logger = get_logger(__name__)


class TestControllers:
    def setup_class(self):
        self.user_sandbox = KeycloakUser(
            username="test",
            groups=["sandbox"],
            roles=[Role.Administrator],
            id="0",
            first_name="",
            last_name="",
        )
        self.user_no_org = KeycloakUser(
            username="test",
            groups=[],
            roles=[Role.Administrator],
            id="1",
            first_name="",
            last_name="",
        )
        self.user_regular = KeycloakUser(
            username="test",
            groups=["sandbox"],
            roles=[Role.ROLE_1],
            id="2",
            first_name="",
            last_name="",
        )
        self.db = next(get_db())
        self.db.execute(delete(models.Organisation))
        self.db.execute(delete(models.PrecomputedValues))
        self.db.commit()

        # Store default body
        filename = "tests/files/algorithm_1_v1_0.json"
        with open(filename) as file:
            data = json.load(file)
        self.body = schemas.AlgoritmeVersionContent(**data)

        sandbox_org = models.Organisation(
            code="sandbox",
            org_id="sandbox",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
        )
        self.db.add(sandbox_org)
        self.db.commit()
        # Post one algorithm to share among tests
        post_response = controllers.post_one("sandbox", self.body, self.db, self.user_sandbox)
        self.lars_code = post_response.lars_code
        self.first_version_id = post_response.alg_version_id

    def teardown_class(self):
        self.db.execute(delete(models.Organisation))
        self.db.execute(delete(models.PrecomputedValues))
        self.db.commit()
        self.db.close()

    def test_base(self):
        get_all_data = controllers.get_algorithm_summary("sandbox", self.db)
        assert len(get_all_data) == 1

    def test_update_new_version(self):
        filename = "tests/files/algorithm_2_v1_0.json"
        with open(filename) as file:
            data = json.load(file)
        body = schemas.AlgoritmeVersionContent(**dict(data))

        # Update
        put_response = controllers.update_new_version(
            body, self.lars_code, self.db, self.user_sandbox
        )
        assert put_response is not None
        assert put_response.message == "UPDATED_VERSION_CREATED"
        assert put_response.lars_code == self.lars_code
        assert put_response.alg_version_id is not None

        expired = self.db.scalars(
            select(models.ActionHistory).where(
                models.ActionHistory.algoritme_version_id == self.first_version_id,
                models.ActionHistory.operation == schemas.OperationEnum.expired,
            )
        ).all()
        assert [(h.user_id, h.operation) for h in expired] == [
            (self.user_sandbox.username, schemas.OperationEnum.expired)
        ]

        # Update without change in data
        put_response = controllers.update_new_version(
            body, self.lars_code, self.db, self.user_sandbox
        )
        assert hasattr(put_response, "message")

        # Update non-existing version
        with pytest.raises(HTTPException):
            controllers.update_new_version(body, "00000001", self.db, self.user_sandbox)

        # Verify put
        get_response = controllers.get_one_newest(self.lars_code, self.db)
        assert get_response.goal == "test_new_goal"

    def test_preview_link(self):
        preview_response = controllers.get_preview_link(self.lars_code, self.db, self.user_sandbox)
        assert hasattr(preview_response, "url")

        # Verify background task
        controllers.wait_then_disable_preview(self.lars_code, self.db)
        controllers.disable_preview(
            self.lars_code,
            self.db,
            "",
            reason=schemas.OperationEnum.preview_activated,
        )

        # Verify can't disable if not active
        controllers.disable_preview(
            self.lars_code,
            self.db,
            "",
            reason=schemas.OperationEnum.preview_activated,
        )

    def test_preview_link_wrong_lars(self):
        # Verify wrong lars code gives error
        with pytest.raises(HTTPException):
            controllers.get_preview_link("00000001", self.db, self.user_sandbox)

    def test_post_and_get(self):
        post_response = controllers.post_one("sandbox", self.body, self.db, self.user_sandbox)
        assert hasattr(post_response, "lars_code")
        assert len(post_response.lars_code) == 8

        # Verify post
        get_one_data = controllers.get_one_newest(post_response.lars_code, self.db)
        assert get_one_data.name == "test_name"
        assert get_one_data.organization == "test_organization"
        assert get_one_data.standard_version == "1.0"

    def test_remove(self):
        remove_response = controllers.remove_one(self.lars_code, self.db)
        assert remove_response is None

        # Test if actually removed
        with pytest.raises(HTTPException):
            controllers.get_one_newest(self.lars_code, self.db)

        # Verify remove when nothing there
        with pytest.raises(HTTPException):
            controllers.remove_one(self.lars_code, self.db)

    def test_set_highlighted_algorithms(self):
        controllers.set_highlighted_algorithms(self.db)
        stmt = select(models.PrecomputedValues).filter_by(
            key=PreComputedValues.highlighted_algorithms
        )
        results = self.db.execute(stmt).scalars().all()
        stored_languages = {r.language for r in results}
        expected_languages = set(Language)
        for r in results:
            assert r.key == PreComputedValues.highlighted_algorithms
        assert len(results) == len(Language)
        assert stored_languages == expected_languages

    def test_webform_get_orgs(self, mocker):
        fake_orgs = [
            schemas.OrganisationConfig(
                name="Test Org",
                code="test_org",
                org_id="test_org_id",
                roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
                flow=Flow.SELF_PUBLISH_TWO,
                show_page=True,
                id=0,
            )
        ]
        mocker.patch(
            "app.controllers.organisation.webform.OrganisationDetailsRepository.get_org_configs_by_lang",
            return_value=fake_orgs,
        )
        mocker.patch(
            "app.controllers.organisation.webform.OrganisationDetailsRepository.count_org_configs_by_lang",
            return_value=len(fake_orgs),
        )
        response = controllers.get_orgs(self.db, self.user_sandbox)
        assert isinstance(response, schemas.GetOrganisationsResponse)
        assert len(response.organisations) == len(fake_orgs)
        assert response.count == 1

    def test_webform_get_orgs_regular_user(self, mocker):
        fake_orgs = [
            schemas.OrganisationConfig(
                name="Test Org",
                code="test_org",
                org_id="test_org_id",
                roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
                flow=Flow.SELF_PUBLISH_TWO,
                show_page=True,
                id=0,
            )
        ]
        # patch de methode die in de if branch wordt aangeroepen
        mocker.patch(
            "app.controllers.organisation.webform.OrganisationDetailsRepository.get_org_configs_by_org_id_list_by_lang",
            return_value=fake_orgs,
        )
        mocker.patch(
            "app.controllers.organisation.webform.OrganisationDetailsRepository.count_org_configs_by_org_id_list_by_lang",
            return_value=len(fake_orgs),
        )
        response = controllers.get_orgs(self.db, self.user_regular)
        assert isinstance(response, schemas.GetOrganisationsResponse)
        assert len(response.organisations) == len(fake_orgs)
        assert response.count == 1

    def test_webform_is_unique_code_unique(self, mocker):
        fake_org = schemas.OrganisationConfigIn(
            name="Test Org",
            code="test_org",
            org_id="test_org_id",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
        )

        mocker.patch(
            "app.controllers.organisation.webform.OrganisationRepository.get_by_code",
            return_value=None,
        )
        result = controllers.is_unique_code(self.db, fake_org)
        assert result is True

    def test_webform_is_unique_code_duplicate(self, mocker):
        fake_org = schemas.OrganisationConfigIn(
            name="Test Org",
            code="test_org",
            org_id="test_org_id",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
        )

        fake_db_org = schemas.OrganisationDB(
            id=1,
            code="test_org",
            org_id="test_org_id",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            show_page=True,
            flow=Flow.SELF_PUBLISH_TWO,
        )

        mocker.patch(
            "app.controllers.organisation.webform.OrganisationRepository.get_by_code",
            return_value=fake_db_org,
        )
        # Expect HTTPException
        with pytest.raises(HTTPException) as exc_info:
            controllers.is_unique_code(self.db, fake_org)

        assert exc_info.value.status_code == 409
        assert exc_info.value.detail == "CODE_TAKEN"

    def test_webform_is_unique_org_id_unique(self, mocker):
        fake_org = schemas.OrganisationConfigIn(
            name="Test Org",
            code="test_org",
            org_id="test_org_id",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
        )

        mocker.patch(
            "app.controllers.organisation.webform.OrganisationRepository.get_by_org_id",
            return_value=None,
        )
        result = controllers.is_unique_org_id(self.db, fake_org)
        assert result is True

    def test_webform_is_unique_org_id_duplicate(self, mocker):
        fake_org = schemas.OrganisationConfigIn(
            name="Test Org",
            code="test_org",
            org_id="test_org_id",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
        )

        fake_db_org = schemas.OrganisationDB(
            id=1,
            code="test_org",
            org_id="test_org_id",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            show_page=True,
            flow=Flow.SELF_PUBLISH_TWO,
        )

        mocker.patch(
            "app.controllers.organisation.webform.OrganisationRepository.get_by_org_id",
            return_value=fake_db_org,
        )
        # Expect HTTPException
        with pytest.raises(HTTPException) as exc_info:
            controllers.is_unique_org_id(self.db, fake_org)

        assert exc_info.value.status_code == 409
        assert exc_info.value.detail == "ORG_ID_TAKEN"

    def test_webform_is_unique_name_unique(self, mocker):
        fake_org = schemas.OrganisationConfigIn(
            name="Test Org",
            code="test_org",
            org_id="test_org_id",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
        )

        mocker.patch(
            "app.controllers.organisation.webform.OrganisationDetailsRepository.get_by_name",
            return_value=None,
        )
        result = controllers.is_unique_name(self.db, fake_org)
        assert result is True

    def test_webform_is_unique_name_duplicate(self, mocker):
        fake_org = schemas.OrganisationConfigIn(
            name="Test Org",
            code="test_org",
            org_id="test_org_id",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
        )

        fake_db_org = schemas.OrganisationDetailsDB(
            id=1,
            create_dt=datetime.datetime.now(),
            show_page=True,
            code="test_org",
            org_id="test_org_id",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            name="Test Org",
            organisation_id=1,
            language=Language.NLD,
        )

        mocker.patch(
            "app.controllers.organisation.webform.OrganisationDetailsRepository.get_by_name",
            return_value=fake_db_org,
        )
        # Expect HTTPException
        with pytest.raises(HTTPException) as exc_info:
            controllers.is_unique_name(self.db, fake_org)

        assert exc_info.value.status_code == 409
        assert exc_info.value.detail == "NAME_TAKEN"

    def test_webform_create_org(self, mocker):
        self.db = next(get_db())
        self.db.execute(delete(models.OrganisationDetails))
        self.db.execute(delete(models.Organisation))
        self.db.commit()

        fake_config = schemas.OrganisationConfigIn(
            name="Test Org",
            code="test_org",
            org_id="test_org_id",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
        )

        mocker.patch("app.controllers.organisation.webform.is_unique_name", return_value=True)
        mocker.patch("app.controllers.organisation.webform.is_unique_code", return_value=True)
        mocker.patch("app.controllers.organisation.webform.is_unique_org_id", return_value=True)

        fake_org_config = schemas.OrganisationConfig(
            id=1,
            name="Test Org",
            code="test_org",
            org_id="test_org_id",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
            show_page=True,
        )
        mocker.patch(
            "app.controllers.organisation.webform.OrganisationDetailsRepository.get_org_configs_by_org_id_by_lang",
            return_value=fake_org_config,
        )

        result = controllers.create_org(self.db, fake_config)

        assert result.name == "Test Org"
        assert result.code == "test_org"
        assert result.org_id == "test_org_id"

        # Check DB contains Organisation and OrganisationDetails
        org_in_db = self.db.query(models.Organisation).filter_by(code="test_org").first()
        org_detail_in_db = (
            self.db.query(models.OrganisationDetails).filter_by(name="Test Org").first()
        )
        assert org_in_db is not None
        assert org_detail_in_db is not None
        assert org_detail_in_db.organisation_id == org_in_db.id

        self.db.close()
