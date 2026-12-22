"""Coverage for the synchronous private branch checks in Authoriser.

The async __call__ resolves Keycloak + DB + flow config — too heavy for a
unit test. The four private check methods are pure synchronous logic and
encode the authorisation rules; testing them directly proves the rules
hold.
"""

from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.middleware.authorisation.schemas import Permission, Role
from app.services.keycloak.schemas import KeycloakUser


def _user(groups=None, roles=None):
    return KeycloakUser(
        id="u",
        username="u@example.com",
        first_name="F",
        last_name="L",
        groups=groups or [],
        roles=roles or [],
    )


@pytest.fixture
def auth():
    # AuthType doesn't matter for the private-method tests; the methods are
    # invoked directly via Python name-mangling.
    return Authoriser(AuthType.BaseOnly)


# ---------- __check_org_membership -------------------------------------------


class TestCheckOrgMembership:
    def test_passes_when_user_is_in_org(self, auth):
        user = _user(groups=["org_a"])
        # No exception means pass — the check just raises on mismatch
        auth._Authoriser__check_org_membership(user, "org_a")

    def test_passes_when_user_has_all_groups_role(self, auth):
        # all_groups role bypasses per-org membership
        user = _user(groups=[], roles=[Role.AllGroups])
        auth._Authoriser__check_org_membership(user, "org_a")

    def test_raises_403_when_not_in_org(self, auth):
        user = _user(groups=["other_org"])
        with pytest.raises(HTTPException) as ei:
            auth._Authoriser__check_org_membership(user, "org_a")
        assert ei.value.status_code == 403
        # Error code embeds the missing org for the frontend to surface
        assert "ORGANISATION_ORG_A_MISSING" in ei.value.detail


# ---------- __check_role_ownership -------------------------------------------


class TestCheckRoleOwnership:
    def test_passes_when_role_present(self, auth):
        user = _user(roles=[Role.ROLE_1, Role.ICTU])
        auth._Authoriser__check_role_ownership(user, Role.ICTU)

    def test_raises_403_when_role_missing(self, auth):
        user = _user(roles=[Role.ROLE_1])
        with pytest.raises(HTTPException) as ei:
            auth._Authoriser__check_role_ownership(user, Role.ICTU)
        assert ei.value.status_code == 403
        assert "ROLE_ICTU_MISSING" in ei.value.detail

    def test_content_editor_role_passes_when_present(self, auth):
        # brok 4.1 (frontend-cms skeleton): roles are additive, so a user with
        # both an existing role and content_editor must pass this check --
        # proves the "one account, two frontends" model, not just that the
        # new role exists in isolation.
        user = _user(roles=[Role.ROLE_1, Role.ContentEditor])
        auth._Authoriser__check_role_ownership(user, Role.ContentEditor)

    def test_content_editor_role_raises_403_when_missing(self, auth):
        user = _user(roles=[Role.ROLE_1])
        with pytest.raises(HTTPException) as ei:
            auth._Authoriser__check_role_ownership(user, Role.ContentEditor)
        assert ei.value.status_code == 403
        assert "ROLE_CONTENT_EDITOR_MISSING" in ei.value.detail


# ---------- __check_permission -----------------------------------------------


class TestCheckPermission:
    def test_passes_when_user_has_permission(self, auth):
        user_config = MagicMock()
        user_config.has_permission.return_value = True
        # No exception
        auth._Authoriser__check_permission(user_config, "org_a", Permission.GET_ALGORITHM_VERSION)
        user_config.has_permission.assert_called_once_with(
            "org_a", Permission.GET_ALGORITHM_VERSION
        )

    def test_raises_403_when_permission_missing(self, auth):
        user_config = MagicMock()
        user_config.has_permission.return_value = False
        with pytest.raises(HTTPException) as ei:
            auth._Authoriser__check_permission(
                user_config, "org_a", Permission.POST_ALGORITHM_VERSION
            )
        assert ei.value.status_code == 403
        assert "PERMISSION_POST_ALGORITHM_VERSION_MISSING" in ei.value.detail


# ---------- __check_state_change_permission ----------------------------------


class TestCheckStateChangePermission:
    def test_passes_when_allowed(self, auth):
        user_config = MagicMock()
        user_config.check_state_change_permission.return_value = True
        auth._Authoriser__check_state_change_permission(user_config, "org_a", "publish", 42)

    def test_raises_403_when_denied(self, auth):
        user_config = MagicMock()
        user_config.check_state_change_permission.return_value = False
        with pytest.raises(HTTPException) as ei:
            auth._Authoriser__check_state_change_permission(user_config, "org_a", "publish", 42)
        assert ei.value.status_code == 403
        assert "STATE_CHANGE_PERMISSION_MISSING" in ei.value.detail


# ---------- Authoriser construction ------------------------------------------


class TestAuthoriserConstruction:
    def test_stores_init_args(self):
        a = Authoriser(
            AuthType.OrgRole,
            admin_auto_success=False,
            role=Role.ICTU,
            permission=Permission.UPDATE_ORG_DETAIL,
            legacy_action_key="publish",
        )
        assert a.authorisation_type == AuthType.OrgRole
        assert a.admin_auto_success is False
        assert a.role == Role.ICTU
        assert a.permission == Permission.UPDATE_ORG_DETAIL
        assert a.legacy_action_key == "publish"

    def test_defaults(self):
        a = Authoriser(AuthType.BaseOnly)
        assert a.admin_auto_success is True
        assert a.role is None
        assert a.permission is None
        assert a.legacy_action_key is None
