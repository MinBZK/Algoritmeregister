"""Coverage for app.services.keycloak.*

Covers:
  - payload_maker.KeycloakPayloadMaker — pure dict-shaping, no I/O
  - data_validator.KeycloakValidator — Pydantic adapters around raw API output
  - repository.KeycloakRepository — wraps KeycloakAdmin, error translation
"""

from datetime import datetime
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from keycloak import (
    KeycloakConnectionError,
    KeycloakError,
    KeycloakPostError,
)

from app.services.keycloak import (
    NotAListError,
    NotValidError,
    UnreadableAttributesError,
)
from app.services.keycloak.data_validator import KeycloakValidator
from app.services.keycloak.payload_maker import KeycloakPayloadMaker
from app.services.keycloak.repository import ConnectionSettings, KeycloakRepository
from app.services.keycloak.schemas import (
    KeycloakUser,
    KeycloakUserNew,
    KeycloakUserUpdate,
)

# ---------- KeycloakPayloadMaker ---------------------------------------------


class TestPayloadMaker:
    def test_update_user_overlays_only_set_fields(self):
        existing = KeycloakUser(
            id="u1",
            username="a@example.com",
            first_name="Alice",
            last_name="Anders",
            roles=["editor"],
            groups=["org_a"],
        )
        update = KeycloakUserUpdate(first_name="Alicia")  # only first_name set
        payload = KeycloakPayloadMaker.update_user(existing, update)

        # Updated field replaces, unset fields keep existing values
        assert payload["firstName"] == "Alicia"
        assert payload["lastName"] == "Anders"
        # email is re-emitted from username (workaround for the API quirk)
        assert payload["email"] == "a@example.com"
        # Attributes carry roles and groups under nested keys
        assert payload["attributes"] == {"roles": ["editor"], "groups": ["org_a"]}

    def test_update_user_replaces_lists_when_supplied(self):
        existing = KeycloakUser(
            id="u1",
            username="a@example.com",
            first_name="Alice",
            last_name="Anders",
            roles=["editor"],
            groups=["org_a"],
        )
        update = KeycloakUserUpdate(roles=["admin"], groups=["org_a", "org_b"])
        payload = KeycloakPayloadMaker.update_user(existing, update)
        assert payload["attributes"] == {"roles": ["admin"], "groups": ["org_a", "org_b"]}

    def test_new_user_payload_has_required_actions(self):
        body = KeycloakUserNew(
            username="new@example.com",
            first_name="N",
            last_name="U",
            roles=["editor"],
            groups=["org_a"],
        )
        payload = KeycloakPayloadMaker.new_user(body)
        assert payload["username"] == "new@example.com"
        assert payload["email"] == "new@example.com"
        assert payload["enabled"] is True
        # New accounts must verify email + set password + configure TOTP on first login
        for action in ("CONFIGURE_TOTP", "UPDATE_PASSWORD", "VERIFY_EMAIL"):
            assert action in payload["requiredActions"]

    def test_new_user_handles_none_lists_as_empty(self):
        body = KeycloakUserNew(username="x@example.com", first_name="X", last_name="Y")
        payload = KeycloakPayloadMaker.new_user(body)
        assert payload["attributes"]["groups"] == []
        assert payload["attributes"]["roles"] == []

    def test_kwargs_to_query_empty(self):
        assert KeycloakPayloadMaker.kwargs_to_query() == {}

    def test_kwargs_to_query_translates_pagination(self):
        q = KeycloakPayloadMaker.kwargs_to_query(limit=25, skip=50)
        assert q == {"max": 25, "first": 50}

    def test_kwargs_to_query_combines_group_role_q(self):
        q = KeycloakPayloadMaker.kwargs_to_query(group="org_a", role="editor", q="amir")
        # group + role merge into a single q string with their prefixes
        assert "groups:org_a" in q["q"]
        assert "roles:editor" in q["q"]
        # free-text q wraps in wildcards under the `search` key
        assert q["search"] == "*amir*"


# ---------- KeycloakValidator ------------------------------------------------


class TestValidator:
    def test_user_happy_path(self):
        raw = {
            "id": "u1",
            "username": "a@example.com",
            "firstName": "Alice",
            "lastName": "Anders",
            "createdTimestamp": datetime.now(),
            "attributes": {"roles": ["editor"], "groups": ["org_a"]},
        }
        validated = KeycloakValidator.user(raw)
        assert validated.username == "a@example.com"
        assert validated.roles == ["editor"]
        assert validated.groups == ["org_a"]

    def test_user_defaults_missing_name_fields(self):
        raw = {
            "id": "u1",
            "username": "a@example.com",
            "createdTimestamp": datetime.now(),
            "attributes": {},
        }
        validated = KeycloakValidator.user(raw)
        # Missing first/last name should fall back to the Dutch placeholder
        assert "Onbekende" in validated.first_name
        assert "Onbekende" in validated.last_name
        assert validated.roles == []
        assert validated.groups == []

    def test_user_from_token(self):
        # The token uses different key names than the user-info endpoint
        token_payload = {
            "preferred_username": "a@example.com",
            "sub": "u1",
            "given_name": "Alice",
            "family_name": "Anders",
            "roles": ["editor"],
            "groups": ["org_a"],
        }
        user = KeycloakValidator.user_from_token(token_payload)
        assert user.id == "u1"
        assert user.username == "a@example.com"

    def test_count_int_passthrough(self):
        assert KeycloakValidator.count(42) == 42
        assert KeycloakValidator.count("7") == 7

    def test_count_raises_424_on_bad_value(self):
        with pytest.raises(HTTPException) as ei:
            KeycloakValidator.count("not-a-number")
        assert ei.value.status_code == 424

    def test_users_validates_list(self):
        raw_list = [
            {
                "id": "u1",
                "username": "a@example.com",
                "createdTimestamp": datetime.now(),
                "attributes": {},
            },
            {
                "id": "u2",
                "username": "b@example.com",
                "createdTimestamp": datetime.now(),
                "attributes": {},
            },
        ]
        result = KeycloakValidator.users(raw_list)
        assert len(result) == 2
        assert {u.id for u in result} == {"u1", "u2"}

    def test_users_rejects_non_list(self):
        with pytest.raises(NotAListError):
            KeycloakValidator.users({"not": "a list"})

    def test_group_and_groups(self):
        g = KeycloakValidator.group({"id": "g1", "name": "Editors"})
        assert g.id == "g1"
        assert g.name == "Editors"

        gs = KeycloakValidator.groups([{"id": "g1", "name": "E"}, {"id": "g2", "name": "F"}])
        assert len(gs) == 2

    def test_groups_rejects_non_list(self):
        with pytest.raises(NotAListError):
            KeycloakValidator.groups("nope")


class TestValidatorMalformedInput:
    """Keycloak output is unvalidated JSON, so the validator has to cope with
    shapes the API should never send. Before these inputs were typed, they blew
    up with an `AttributeError`/`TypeError` from calling `.get()` or `int()` on
    the wrong thing — an opaque 500. They now raise the module's own errors.

    Pinned here because `user_from_token` feeds `get_current_user`: no branch may
    ever hand back a user with *more* rights than the payload justifies.
    """

    def test_user_that_is_not_a_mapping_raises_not_valid(self):
        for payload in ("geen dict", None, 42):
            with pytest.raises(NotValidError):
                KeycloakValidator.user(payload)

    def test_token_that_is_not_a_mapping_raises_not_valid(self):
        with pytest.raises(NotValidError):
            KeycloakValidator.user_from_token("geen dict")

    def test_user_list_containing_a_non_mapping_raises_not_valid(self):
        with pytest.raises(NotValidError):
            KeycloakValidator.users(["nope"])

    def test_group_that_is_not_a_mapping_raises_not_valid(self):
        with pytest.raises(NotValidError):
            KeycloakValidator.group("nope")

    def test_null_attributes_mean_the_user_simply_has_none(self):
        """Keycloak sends `attributes: null` for a user with nothing set. That is
        not an error: no attributes means no roles and no groups."""
        validated = KeycloakValidator.user(
            {
                "id": "u1",
                "username": "a@example.com",
                "createdTimestamp": datetime.now(),
                "attributes": None,
            }
        )

        assert validated.roles == []
        assert validated.groups == []

    @pytest.mark.parametrize("attributes", [[], "tekst", 42])
    def test_unreadable_attributes_raise_instead_of_emptying_the_roles(self, attributes):
        """`roles` and `groups` live in this block (Keycloak's user Attributes tab)
        and `KeycloakPayloadMaker.update_user` writes them straight back on every
        update. Defaulting an unreadable block to `[]` would therefore strip a
        user's permissions on the next save, so it has to raise."""
        with pytest.raises(UnreadableAttributesError):
            KeycloakValidator.user(
                {
                    "id": "u1",
                    "username": "a@example.com",
                    "createdTimestamp": datetime.now(),
                    "attributes": attributes,
                }
            )

    def test_roles_are_read_from_the_attributes_block(self):
        """Mirrors what the Keycloak admin UI stores under Attributes."""
        validated = KeycloakValidator.user(
            {
                "id": "u1",
                "username": "a@example.com",
                "createdTimestamp": datetime.now(),
                "attributes": {
                    "roles": ["admin", "all_groups", "ictu"],
                    "groups": ["org_a"],
                },
            }
        )

        assert validated.roles == ["admin", "all_groups", "ictu"]
        assert validated.groups == ["org_a"]

    def test_token_roles_are_read_from_the_top_level_claim(self):
        """The protocol mapper lifts the same `roles` attribute into a top-level
        token claim, so the token path never looks at `attributes`. This is the
        object every authorisation decision runs on."""
        user = KeycloakValidator.user_from_token(
            {
                "sub": "u1",
                "preferred_username": "a@example.com",
                "roles": ["admin"],
                "groups": ["org_a"],
                "attributes": "onleesbaar",
            }
        )

        assert user.roles == ["admin"]
        assert user.groups == ["org_a"]

    def test_missing_attributes_key_behaves_the_same_as_an_empty_one(self):
        without_key = KeycloakValidator.user(
            {"id": "u1", "username": "a@example.com", "createdTimestamp": datetime.now()}
        )

        assert without_key.roles == []
        assert without_key.groups == []

    @pytest.mark.parametrize("value", [None, [], {}, object()])
    def test_count_rejects_unconvertible_values_with_424(self, value):
        with pytest.raises(HTTPException) as ei:
            KeycloakValidator.count(value)
        assert ei.value.status_code == 424

    def test_count_still_accepts_the_shapes_keycloak_sends(self):
        assert KeycloakValidator.count(42) == 42
        assert KeycloakValidator.count("7") == 7
        assert KeycloakValidator.count(3.9) == 3


# ---------- KeycloakRepository -----------------------------------------------


_FAKE_SETTINGS: ConnectionSettings = {
    "realm_name": "test",
    "server_url": "https://kc.test/",
    "client_id": "id",
    "client_secret_key": "secret",
}


def _make_repo(monkeypatch) -> tuple[KeycloakRepository, MagicMock]:
    """Build a KeycloakRepository whose `.client` is a controllable Mock.

    Returns `(repo, mock_client)` — tests should configure behaviour on the
    mock directly instead of going through `repo.client`, both for clarity
    and so the type checker can follow the mock's attribute access.
    """
    fake_client = MagicMock()
    monkeypatch.setattr(
        "app.services.keycloak.repository.KeycloakAdmin",
        lambda **kwargs: fake_client,
    )
    return KeycloakRepository(_FAKE_SETTINGS), fake_client


class TestRepository:
    def test_init_raises_424_on_connection_error(self, monkeypatch, caplog):
        def _bad_admin(**kwargs):
            raise KeycloakConnectionError("dns lookup failed")

        monkeypatch.setattr("app.services.keycloak.repository.KeycloakAdmin", _bad_admin)
        with pytest.raises(HTTPException) as ei:
            KeycloakRepository(_FAKE_SETTINGS)
        assert ei.value.status_code == 424
        # The internal admin URL is for the operator (log), not for the caller.
        assert ei.value.detail == "KEYCLOAK_UNREACHABLE"
        assert "kc.test" not in str(ei.value.detail)
        assert "kc.test" in caplog.text

    def test_get_all_returns_validated_users(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        now = datetime.now()
        client.get_users.return_value = [
            {
                "id": "u1",
                "username": "a@example.com",
                "firstName": "A",
                "lastName": "B",
                "createdTimestamp": now,
                "attributes": {"roles": ["editor"], "groups": ["org_a"]},
            }
        ]
        users = repo.get_all(limit=10, skip=0, q="amir")
        assert len(users) == 1
        assert users[0].id == "u1"
        # The query payload built by the payload maker reached the client
        assert client.get_users.call_count == 1

    def test_get_count_returns_int(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        client.users_count.return_value = 42
        assert repo.get_count() == 42

    def test_get_user_propagates_validator(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        client.get_user.return_value = {
            "id": "u1",
            "username": "a@example.com",
            "firstName": "A",
            "lastName": "B",
            "createdTimestamp": datetime.now(),
            "attributes": {},
        }
        user = repo.get_user("u1")
        assert user.id == "u1"

    def test_delete_user_returns_none(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        assert repo.delete_user("u1") is None
        client.delete_user.assert_called_once_with("u1")

    def test_create_user_translates_409_to_not_unique(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)

        err = KeycloakPostError(error_message="conflict", response_code=409)
        client.create_user.side_effect = err
        body = KeycloakUserNew(username="dup@example.com", first_name="D", last_name="U")
        with pytest.raises(HTTPException) as ei:
            repo.create_user(body)
        assert ei.value.detail == "NOT_UNIQUE_USERNAME"

    def test_create_user_translates_invalid_email(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        err = KeycloakPostError(error_message="error-invalid-email", response_code=400)
        client.create_user.side_effect = err
        body = KeycloakUserNew(username="bad-email", first_name="D", last_name="U")
        with pytest.raises(HTTPException) as ei:
            repo.create_user(body)
        assert ei.value.detail == "INVALID_EMAIL"

    def test_err_translates_keycloak_error_to_502(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        client.users_count.side_effect = KeycloakError(error_message="boom")
        with pytest.raises(HTTPException) as ei:
            repo.get_count()
        # No response_code on a plain KeycloakError → defaults to 502 bad gateway
        assert ei.value.status_code == 502

    def test_err_translates_connection_error_to_424(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        client.get_users.side_effect = KeycloakConnectionError("unreachable")
        with pytest.raises(HTTPException) as ei:
            repo.get_all()
        assert ei.value.status_code == 424
