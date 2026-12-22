"""Coverage for app.controllers.flow.get_one.

The controller resolves: org → flow config → users-per-role. Tests run
against a real DB session (existing pattern in this repo) for the
organisation lookup and mock the Keycloak repo for user retrieval.
"""

from datetime import datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import delete

from app import models
from app.controllers.flow import get_one
from app.core.org_type_mapping import org_type_mapping
from app.db.database import SessionLocal
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.schemas import Role
from app.schemas.misc import Language, OrgType
from app.services.keycloak.schemas import KeycloakUserFromRepo


def _wipe(db):
    db.execute(delete(models.Organisation))
    db.execute(delete(models.OrganisationDetails))
    db.commit()


class TestFlowGetOne:
    @classmethod
    def teardown_class(cls):
        with SessionLocal() as db:
            _wipe(db)

    def setup_method(self):
        self.db = SessionLocal()
        _wipe(self.db)
        org = models.Organisation(
            code="t_flow",
            org_id="t_flow_id",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
        )
        self.db.add(org)
        self.db.flush()  # assign org.id
        # OrganisationDetails is needed because get_from_keycloak_users dereferences it
        org_detail = models.OrganisationDetails(
            name="Flow Test Org",
            organisation_id=org.id,
            language=Language.NLD,
        )
        self.db.add(org_detail)
        self.db.commit()
        self.org_id = org.org_id

    def teardown_method(self):
        self.db.close()

    def _fake_user(self, user_id: str, roles: list[str], groups: list[str]):
        return KeycloakUserFromRepo(
            id=user_id,
            username=f"{user_id}@example.com",
            first_name="F",
            last_name="L",
            roles=roles,
            groups=groups,
            created_at=datetime.now(),
        )

    def test_get_one_missing_org_raises_404(self, mocker):
        # Keycloak shouldn't even be called when the org doesn't exist
        kc_mock = mocker.patch("app.controllers.flow.KeycloakRepository")
        with pytest.raises(HTTPException) as ei:
            get_one(self.db, "does_not_exist")
        assert ei.value.status_code == 404
        kc_mock.assert_not_called()

    def test_get_one_builds_flow_structure(self, mocker):
        # Mock the two Keycloak fetches (one by group, one by AllGroups role)
        fake_kc = mocker.MagicMock()
        fake_kc.get_all.side_effect = [
            [self._fake_user("u1", roles=[Role.ROLE_1], groups=[self.org_id])],
            [self._fake_user("admin", roles=[Role.AllGroups, Role.ROLE_1], groups=[])],
        ]
        mocker.patch("app.controllers.flow.KeycloakRepository", return_value=fake_kc)

        result = get_one(self.db, self.org_id)
        # Flow.SELF_PUBLISH_TWO's alias + roles list comes from the loader
        assert result.key == Flow.SELF_PUBLISH_TWO
        assert len(result.roles) >= 1
        # Both Keycloak fetches were made (group + AllGroups role)
        assert fake_kc.get_all.call_count == 2
