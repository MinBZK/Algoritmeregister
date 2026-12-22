"""Every endpoint here is a one-line delegation to `app.controllers.user`,
guarded by `Authoriser(...)` declared at the route-decorator level via
`dependencies=` -- not a parameter the view functions themselves take. So,
like `app/routers/templates.py`, calling them directly is a precise,
auth-free unit test of the one line each actually does.
"""

from app.controllers import user as user_controller
from app.routers import user as user_router
from app.schemas.user import User
from app.services.keycloak.schemas import KeycloakUser, KeycloakUserNew, KeycloakUserUpdate


def fake_user(user_id: str = "u1") -> User:
    return User(
        id=user_id,
        username="jan",
        first_name="Jan",
        last_name="Jansen",
        roles=[],
        organisations=[],
    )


class TestGetAllUsers:
    def test_forwards_all_query_params_to_the_controller(self, monkeypatch):
        captured = {}

        def fake(db, limit, skip, q, role, org):
            captured.update(limit=limit, skip=skip, q=q, role=role, org=org)
            return {"users": [], "total": 0}

        monkeypatch.setattr(user_controller, "get_all_users", fake)

        user_router.get_all_users(
            db=object(),  # ty:ignore[invalid-argument-type]
            limit=20,
            skip=5,
            q="jan",
            role="admin",
            org="org-1",
        )

        assert captured == {
            "limit": 20,
            "skip": 5,
            "q": "jan",
            "role": "admin",
            "org": "org-1",
        }


class TestCreateUser:
    def test_delegates_to_the_controller(self, monkeypatch):
        expected = fake_user()
        captured = {}

        def fake(db, body, granted_by):
            captured["granted_by"] = granted_by
            return expected

        monkeypatch.setattr(user_controller, "create_user", fake)
        creator = KeycloakUser(
            id="c1", username="ictu", first_name="", last_name="", roles=["ictu"], groups=[]
        )

        result = user_router.create_user(
            db=object(),  # ty:ignore[invalid-argument-type]
            user=creator,
            body=KeycloakUserNew(username="jan"),
        )

        assert result is expected
        # the creator is passed on so the controller can cap the grant.
        assert captured["granted_by"] is creator


class TestGetMe:
    def test_looks_up_the_current_users_own_id(self, monkeypatch):
        expected = fake_user("me-id")
        captured = {}

        def fake(db, user_id):
            captured["user_id"] = user_id
            return expected

        monkeypatch.setattr(user_controller, "get_user", fake)

        current_user = KeycloakUser(
            groups=[],
            roles=[],
            first_name="Jan",
            last_name="Jansen",
            username="jan",
            id="me-id",
        )

        result = user_router.get_me(
            db=object(),  # ty:ignore[invalid-argument-type]
            user=current_user,
        )

        assert result is expected
        assert captured["user_id"] == "me-id"


class TestGetUser:
    def test_delegates_to_the_controller(self, monkeypatch):
        expected = fake_user("other-id")
        monkeypatch.setattr(user_controller, "get_user", lambda db, user_id: expected)

        result = user_router.get_user(
            db=object(),  # ty:ignore[invalid-argument-type]
            user_id="other-id",
        )

        assert result is expected


class TestUpdateUser:
    def test_delegates_to_the_controller(self, monkeypatch):
        expected = fake_user("other-id")
        captured = {}

        def fake(db, user_id, body):
            captured.update(user_id=user_id, body=body)
            return expected

        monkeypatch.setattr(user_controller, "update_user", fake)

        body = KeycloakUserUpdate(first_name="Nieuw")
        result = user_router.update_user(
            db=object(),  # ty:ignore[invalid-argument-type]
            user_id="other-id",
            body=body,
        )

        assert result is expected
        assert captured == {"user_id": "other-id", "body": body}


class TestDeleteUser:
    def test_delegates_to_the_controller(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            user_controller, "delete_user", lambda user_id: captured.setdefault("user_id", user_id)
        )

        user_router.delete_user(user_id="other-id")

        assert captured["user_id"] == "other-id"


class TestUserRolesTolerateUnknownValues:
    """A group-restricted account can carry a group id in its Keycloak ``roles`` attribute.
    That value is inert (org access is driven by ``groups``), but the strict ``list[Role]``
    response typing used to 500 the whole user list on it. It must be dropped, not fatal.
    """

    def test_unknown_role_values_are_dropped(self):
        user = User(
            username="jan",
            first_name="Jan",
            last_name="Jansen",
            roles=["role_1", "339638", "orgdetail"],
            organisations=[],
            id="u1",
        )

        assert [r.value for r in user.roles] == ["role_1", "orgdetail"]

    def test_valid_roles_pass_through_unchanged(self):
        user = User(
            username="jan",
            first_name="Jan",
            last_name="Jansen",
            roles=["admin", "content_editor"],
            organisations=[],
            id="u1",
        )

        assert [r.value for r in user.roles] == ["admin", "content_editor"]
