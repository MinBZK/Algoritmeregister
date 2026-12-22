"""`Authoriser.__call__` -- the actual FastAPI dependency every protected
route goes through -- was entirely untested (the existing `test_authoriser.py`
only covers the four private check methods directly, deliberately skipping
this "too heavy for a unit test" per its own docstring). It's heavy only
because of its `Depends(...)`-injected parameters; called directly as a
plain async function (driven via `asyncio.run` -- no pytest-asyncio/anyio
test plugin is configured in this project) with `get_from_keycloak_user`
and `UserConfiguration` monkeypatched, it's a precise, DB-free unit test of
the actual dispatch table (which AuthType maps to which check, and which
path/query params each one requires).
"""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.middleware.authorisation import authoriser as authoriser_module
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.middleware.authorisation.schemas import Permission, Role
from app.middleware.authorisation.user_configuration import UserConfiguration
from app.schemas.user import User
from app.services.keycloak.schemas import KeycloakUser


def keycloak_user(roles=None, groups=None) -> KeycloakUser:
    return KeycloakUser(
        id="u1",
        username="u@example.com",
        first_name="F",
        last_name="L",
        groups=groups or [],
        roles=roles or [],
    )


def fake_request(path_params=None, query_params=None) -> SimpleNamespace:
    return SimpleNamespace(path_params=path_params or {}, query_params=query_params or {})


@pytest.fixture(autouse=True)
def _stub_user_lookup(monkeypatch):
    # get_from_keycloak_user() hits the DB (OrganisationDetailsRepository);
    # Authoriser.__call__ only reads .roles/.organisations off its result,
    # so a plain User with empty organisations is a faithful, DB-free stand-in.
    def fake(db, kc_user):
        return User(
            id=kc_user.id,
            username=kc_user.username,
            first_name=kc_user.first_name,
            last_name=kc_user.last_name,
            roles=kc_user.roles,
            organisations=[],
        )

    monkeypatch.setattr(authoriser_module, "get_from_keycloak_user", fake)


def call(authoriser: Authoriser, *, roles=None, groups=None, path_params=None, query_params=None):
    asyncio.run(
        authoriser(
            keycloak_user=keycloak_user(roles=roles, groups=groups),
            db=object(),  # ty:ignore[invalid-argument-type]
            request=fake_request(  # ty:ignore[invalid-argument-type]
                path_params=path_params, query_params=query_params
            ),
        )
    )


class TestDisabledAndAdminBypass:
    def test_disabled_role_is_rejected_before_anything_else(self):
        authoriser = Authoriser(AuthType.RoleOnly, role=Role.ICTU)

        with pytest.raises(HTTPException) as ei:
            call(authoriser, roles=[Role.Disabled])

        assert ei.value.status_code == 403
        assert ei.value.detail == "USER_NOT_ACTIVATED"

    def test_admin_bypasses_every_check_by_default(self):
        # RoleOnly with a role the user doesn't have -- would 403 if the
        # admin bypass didn't short-circuit first.
        authoriser = Authoriser(AuthType.RoleOnly, role=Role.ICTU)

        call(authoriser, roles=[Role.Administrator])  # must not raise

    def test_admin_bypass_can_be_turned_off(self):
        authoriser = Authoriser(AuthType.RoleOnly, role=Role.ICTU, admin_auto_success=False)

        with pytest.raises(HTTPException) as ei:
            call(authoriser, roles=[Role.Administrator])

        assert ei.value.status_code == 403


class TestBaseOnly:
    def test_any_activated_user_passes(self):
        authoriser = Authoriser(AuthType.BaseOnly)

        call(authoriser, roles=[])  # must not raise


class TestOrgOnly:
    def test_missing_organisation_id_path_param_is_a_server_error(self):
        authoriser = Authoriser(AuthType.OrgOnly)

        with pytest.raises(HTTPException) as ei:
            call(authoriser, path_params={})

        assert ei.value.status_code == 500

    def test_member_of_the_org_passes(self):
        authoriser = Authoriser(AuthType.OrgOnly)

        call(
            authoriser, groups=["org_a"], path_params={"organisation_id": "org_a"}
        )  # must not raise

    def test_non_member_is_rejected(self):
        authoriser = Authoriser(AuthType.OrgOnly)

        with pytest.raises(HTTPException) as ei:
            call(authoriser, groups=["org_b"], path_params={"organisation_id": "org_a"})

        assert ei.value.status_code == 403


class TestRoleOnly:
    def test_missing_role_on_the_authoriser_itself_is_a_server_error(self):
        authoriser = Authoriser(AuthType.RoleOnly)

        with pytest.raises(HTTPException) as ei:
            call(authoriser)

        assert ei.value.status_code == 500

    def test_user_without_the_role_is_rejected(self):
        authoriser = Authoriser(AuthType.RoleOnly, role=Role.ICTU)

        with pytest.raises(HTTPException) as ei:
            call(authoriser, roles=[Role.ROLE_1])

        assert ei.value.status_code == 403


class TestOrgRole:
    def test_missing_either_param_is_a_server_error(self):
        authoriser = Authoriser(AuthType.OrgRole, role=Role.ICTU)

        with pytest.raises(HTTPException) as ei:
            call(authoriser, path_params={})

        assert ei.value.status_code == 500

    def test_both_org_membership_and_role_are_checked(self):
        authoriser = Authoriser(AuthType.OrgRole, role=Role.ICTU)

        # In the org, but missing the role -- proves the role check also runs,
        # not just org membership.
        with pytest.raises(HTTPException) as ei:
            call(
                authoriser,
                groups=["org_a"],
                roles=[Role.ROLE_1],
                path_params={"organisation_id": "org_a"},
            )

        assert "ROLE_ICTU_MISSING" in ei.value.detail

    def test_passes_when_both_hold(self):
        authoriser = Authoriser(AuthType.OrgRole, role=Role.ICTU)

        call(
            authoriser,
            groups=["org_a"],
            roles=[Role.ICTU],
            path_params={"organisation_id": "org_a"},
        )  # must not raise


class TestOrgPermission:
    def test_missing_either_param_is_a_server_error(self):
        authoriser = Authoriser(AuthType.OrgPermission, permission=Permission.GET_ALGORITHM_VERSION)

        with pytest.raises(HTTPException) as ei:
            call(authoriser, path_params={})

        assert ei.value.status_code == 500

    def test_delegates_to_user_configuration_has_permission(self, monkeypatch):
        authoriser = Authoriser(AuthType.OrgPermission, permission=Permission.GET_ALGORITHM_VERSION)
        monkeypatch.setattr(UserConfiguration, "has_permission", lambda self, org, perm: True)

        call(authoriser, path_params={"organisation_id": "org_a"})  # must not raise

    def test_rejects_when_user_configuration_says_no(self, monkeypatch):
        authoriser = Authoriser(AuthType.OrgPermission, permission=Permission.GET_ALGORITHM_VERSION)
        monkeypatch.setattr(UserConfiguration, "has_permission", lambda self, org, perm: False)

        with pytest.raises(HTTPException) as ei:
            call(authoriser, path_params={"organisation_id": "org_a"})

        assert ei.value.status_code == 403
        assert "PERMISSION_GET_ALGORITHM_VERSION_MISSING" in ei.value.detail


class TestOrgRightStateChange:
    def test_missing_org_and_no_legacy_key_is_a_server_error(self, monkeypatch):
        authoriser = Authoriser(AuthType.OrgRightStateChange)
        monkeypatch.setattr(
            UserConfiguration, "check_state_change_permission", lambda *a, **k: True
        )

        with pytest.raises(HTTPException) as ei:
            call(authoriser, path_params={})

        assert ei.value.status_code == 500

    def test_falls_back_to_the_legacy_action_key_when_not_in_the_path(self, monkeypatch):
        captured = {}

        def fake(self, org, action_key, alg_version_id=None):
            captured["action_key"] = action_key
            return True

        authoriser = Authoriser(AuthType.OrgRightStateChange, legacy_action_key="publish")
        monkeypatch.setattr(UserConfiguration, "check_state_change_permission", fake)

        call(authoriser, path_params={"organisation_id": "org_a"})

        assert captured["action_key"] == "publish"

    @pytest.mark.critical
    def test_resolves_the_version_from_the_path_lars_and_ignores_the_query_string(
        self, monkeypatch
    ):
        """SELF_PUBLISH_TWO decides requester vs. approver from this id.
        A client-supplied id let the author of a draft pose as its approver."""
        captured = {}

        def fake(self, org, action_key, alg_version_id=None):
            captured["alg_version_id"] = alg_version_id
            return True

        def latest(self, lars, lang):
            captured["lars"] = lars
            return SimpleNamespace(id=7)

        authoriser = Authoriser(AuthType.OrgRightStateChange)
        monkeypatch.setattr(UserConfiguration, "check_state_change_permission", fake)
        monkeypatch.setattr(
            authoriser_module.AlgoritmeVersionRepository, "get_latest_by_lars_by_lang", latest
        )

        call(
            authoriser,
            path_params={
                "organisation_id": "org_a",
                "algorithm_id": "00000001",
                "action_name": "publish",
            },
            query_params={"algorithm_version_id": "42"},
        )

        assert captured == {"lars": "00000001", "alg_version_id": 7}

    def test_a_non_numeric_query_string_id_no_longer_crashes(self, monkeypatch):
        """`int("x")` used to raise inside the dependency -> unhandled 500."""
        monkeypatch.setattr(
            UserConfiguration, "check_state_change_permission", lambda *a, **k: True
        )

        call(
            Authoriser(AuthType.OrgRightStateChange),
            path_params={"organisation_id": "org_a", "action_name": "publish"},
            query_params={"algorithm_version_id": "x"},
        )  # must not raise

    def test_rejects_when_user_configuration_says_no(self, monkeypatch):
        authoriser = Authoriser(AuthType.OrgRightStateChange)
        monkeypatch.setattr(
            UserConfiguration, "check_state_change_permission", lambda *a, **k: False
        )

        with pytest.raises(HTTPException) as ei:
            call(
                authoriser,
                path_params={"organisation_id": "org_a", "action_name": "publish"},
            )

        assert ei.value.status_code == 403
        assert ei.value.detail == "REQUIRED_STATE_CHANGE_PERMISSION_MISSING"


class TestUserWithoutAnyAttributes:
    """A Keycloak account whose Attributes tab is empty arrives here with
    `roles == []` and `groups == []`. Note that `Role.Disabled` is an opt-in
    deny, so such a user is *not* stopped by the activation check -- these cases
    pin down exactly how far an account with no roles at all can get.
    """

    def test_is_rejected_by_every_organisation_scoped_check(self):
        for authoriser, path_params in (
            (Authoriser(AuthType.OrgOnly), {"organisation_id": "org_a"}),
            (Authoriser(AuthType.RoleOnly, role=Role.ICTU), {}),
            (Authoriser(AuthType.OrgRole, role=Role.ICTU), {"organisation_id": "org_a"}),
            (
                Authoriser(AuthType.OrgPermission, permission=Permission.POST_ALGORITHM_VERSION),
                {"organisation_id": "org_a"},
            ),
            (
                Authoriser(AuthType.OrgRightStateChange),
                {"organisation_id": "org_a", "action_name": "publish"},
            ),
        ):
            with pytest.raises(HTTPException) as ei:
                call(authoriser, roles=[], groups=[], path_params=path_params)

            assert ei.value.status_code == 403, authoriser.authorisation_type

    def test_cannot_reach_an_organisation_by_claiming_one_in_the_path(self):
        """Group membership comes from the token, never from the URL."""
        authoriser = Authoriser(AuthType.OrgOnly)

        with pytest.raises(HTTPException) as ei:
            call(authoriser, roles=[], groups=[], path_params={"organisation_id": "org_a"})

        assert ei.value.detail == "REQUIRED_ORGANISATION_ORG_A_MISSING"

    def test_has_no_permissions_at_all_in_any_organisation(self):
        user = User(
            id="u1",
            username="u@example.com",
            first_name="F",
            last_name="L",
            roles=[],
            organisations=[],
        )

        config = UserConfiguration(user, db=None)  # ty:ignore[invalid-argument-type]

        assert config.has_permission("org_a", Permission.POST_ALGORITHM_VERSION) is False

    def test_reaches_only_the_base_only_endpoints(self):
        """The one thing left: read-only endpoints guarded by BaseOnly, which by
        design ask for nothing beyond being an activated, logged-in user."""
        call(Authoriser(AuthType.BaseOnly), roles=[], groups=[])  # must not raise
