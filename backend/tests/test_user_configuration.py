"""`UserConfiguration` translates a user's roles + their organisations' flow
into concrete permissions and allowed state-change actions -- this is the
actual authorisation business logic behind `Authoriser`'s OrgPermission/
OrgRightStateChange checks, and it was almost entirely untested (17%). The
SELF_PUBLISH_TWO flow's dynamic role assignment (release-requester vs.
approver, resolved via a DB lookup) is real, non-obvious logic worth
covering on its own.
"""

import pytest
from fastapi import HTTPException

from app.crud.self_service_logging import SelfServiceLoggingRepository
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.config.ICTU_LAST import STATE_CHANGE_ACTIONS as ICTU_LAST_ACTIONS
from app.middleware.authorisation.schemas import Permission, Role
from app.middleware.authorisation.user_configuration import UserConfiguration
from app.schemas.organization import OrganisationConfig
from app.schemas.user import User


def org(org_id: str, flow: Flow) -> OrganisationConfig:
    return OrganisationConfig(
        id=1, name=org_id, code=org_id, org_id=org_id, flow=flow, show_page=True
    )


def user(roles=None, organisations=None, username="u@example.com") -> User:
    return User(
        id="u1",
        username=username,
        first_name="F",
        last_name="L",
        roles=roles or [],
        organisations=organisations or [],
    )


class _FakeDb:
    # SelfServiceLoggingRepository.__del__ commits on GC -- every
    # UserConfiguration in this file gets one of these instead of a bare
    # object() so that path never blows up during teardown.
    def commit(self):
        pass


def make_config(user_obj: User) -> UserConfiguration:
    return UserConfiguration(user_obj, db=_FakeDb())  # ty:ignore[invalid-argument-type]


class TestHasPermission:
    def test_unknown_org_context_has_no_permissions(self):
        config = make_config(user(roles=[Role.ROLE_1]))

        assert config.has_permission("unknown-org", Permission.GET_ALGORITHM_VERSION) is False

    def test_role_1_can_post_and_put_in_ictu_last(self):
        config = make_config(
            user(roles=[Role.ROLE_1], organisations=[org("org-a", Flow.ICTU_LAST)])
        )

        assert config.has_permission("org-a", Permission.POST_ALGORITHM_VERSION) is True
        assert config.has_permission("org-a", Permission.PUT_ALGORITHM_VERSION) is True

    def test_ictu_role_cannot_post_in_ictu_last(self):
        # ROLE_PERMISSION_MAPPING for ICTU only grants GET + PUT, not POST --
        # ICTU publishes/edits, it doesn't create new versions on someone
        # else's behalf.
        config = make_config(user(roles=[Role.ICTU], organisations=[org("org-a", Flow.ICTU_LAST)]))

        assert config.has_permission("org-a", Permission.POST_ALGORITHM_VERSION) is False
        assert config.has_permission("org-a", Permission.GET_ALGORITHM_VERSION) is True

    def test_permissions_are_scoped_per_organisation(self):
        # The same user has ROLE_1 in one org and nothing in another --
        # has_permission must not leak permissions across org context.
        config = make_config(
            user(roles=[Role.ROLE_1], organisations=[org("org-a", Flow.ICTU_LAST)])
        )

        assert config.has_permission("org-b", Permission.GET_ALGORITHM_VERSION) is False


class TestCheckStateChangePermissionAdmin:
    def test_admin_gets_every_action_across_all_roles(self):
        config = make_config(
            user(roles=[Role.Administrator], organisations=[org("org-a", Flow.ICTU_LAST)])
        )

        for key in ("release", "publish", "retract"):
            assert config.check_state_change_permission("org-a", key) is True


class TestCheckStateChangePermissionIctuLast:
    def test_role_1_can_release_and_retract_but_not_publish(self):
        config = make_config(
            user(roles=[Role.ROLE_1], organisations=[org("org-a", Flow.ICTU_LAST)])
        )

        assert config.check_state_change_permission("org-a", "release") is True
        assert config.check_state_change_permission("org-a", "retract") is True
        assert config.check_state_change_permission("org-a", "publish") is False

    def test_unknown_org_context_has_no_state_change_permissions(self):
        config = make_config(user(roles=[Role.ROLE_1]))

        assert config.check_state_change_permission("unknown-org", "release") is False


class TestCheckStateChangePermissionSelfPublishTwo:
    def test_requires_an_algorithm_version_id(self):
        config = make_config(
            user(roles=[Role.ROLE_1], organisations=[org("org-a", Flow.SELF_PUBLISH_TWO)])
        )

        with pytest.raises(HTTPException) as ei:
            config.check_state_change_permission("org-a", "release_to_2", alg_version_id=None)

        assert ei.value.status_code == 400

    def test_a_pending_self_service_logging_row_grants_the_requester_role(self, monkeypatch):
        # A row exists -- this user is the one who requested the release, so
        # they only get ROLE_1 (requester) actions, never ROLE_2 (approver).
        monkeypatch.setattr(
            SelfServiceLoggingRepository,
            "get_by_algorithm_version_id_and_user",
            lambda self, alg_version_id, user_id: object(),
        )
        config = make_config(
            user(roles=[Role.ROLE_1], organisations=[org("org-a", Flow.SELF_PUBLISH_TWO)])
        )

        assert (
            config.check_state_change_permission("org-a", "release_to_2", alg_version_id=1) is True
        )
        assert config.check_state_change_permission("org-a", "publish", alg_version_id=1) is False

    def test_no_self_service_logging_row_grants_the_approver_role(self, monkeypatch):
        # No row -- this user did not request it, so they act as the
        # approver (ROLE_2) instead.
        monkeypatch.setattr(
            SelfServiceLoggingRepository,
            "get_by_algorithm_version_id_and_user",
            lambda self, alg_version_id, user_id: None,
        )
        config = make_config(
            user(roles=[Role.ROLE_1], organisations=[org("org-a", Flow.SELF_PUBLISH_TWO)])
        )

        assert config.check_state_change_permission("org-a", "publish", alg_version_id=1) is True
        assert (
            config.check_state_change_permission("org-a", "release_to_2", alg_version_id=1) is False
        )


class TestActionOrdering:
    def test_returned_actions_preserve_the_flow_configs_declared_order(self):
        # _state_change_permissions filters context["state_change_actions"]
        # (already flow-declared-order) rather than iterating the role
        # mapping, so admin's actions come back release -> publish -> retract
        # regardless of dict insertion order elsewhere.
        config = make_config(
            user(roles=[Role.Administrator], organisations=[org("org-a", Flow.ICTU_LAST)])
        )

        actions = config._state_change_permissions("org-a")

        assert [a.key for a in actions] == [a.key for a in ICTU_LAST_ACTIONS.values()]
