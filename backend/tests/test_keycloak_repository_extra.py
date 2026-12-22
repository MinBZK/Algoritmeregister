"""Fills the gaps `test_keycloak_service.py::TestRepository` leaves in
`KeycloakRepository`: `get_groups`, `get_group_members`, `update_user`,
`create_user`'s success path and its plain-`KeycloakError` branch, and
`__err__`'s status-code resolution edge cases (explicit override, a
string-valued response_code, and a genuinely unresolvable one falling back
to 502). Same `.client`-is-a-Mock pattern as the existing file.
"""

from datetime import datetime
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from keycloak import KeycloakError, KeycloakPostError

from app.services.keycloak.repository import (
    KEYCLOAK_REQUEST_FAILED,
    ConnectionSettings,
    KeycloakRepository,
)
from app.services.keycloak.schemas import KeycloakUserUpdate

_FAKE_SETTINGS: ConnectionSettings = {
    "realm_name": "test",
    "server_url": "https://kc.test/",
    "client_id": "id",
    "client_secret_key": "secret",
}


def _make_repo(monkeypatch) -> tuple[KeycloakRepository, MagicMock]:
    fake_client = MagicMock()
    monkeypatch.setattr(
        "app.services.keycloak.repository.KeycloakAdmin",
        lambda **kwargs: fake_client,
    )
    return KeycloakRepository(_FAKE_SETTINGS), fake_client


def _keycloak_user_dict(user_id: str = "u1") -> dict:
    return {
        "id": user_id,
        "username": "a@example.com",
        "firstName": "A",
        "lastName": "B",
        "createdTimestamp": datetime.now(),
        "attributes": {"roles": [], "groups": []},
    }


class TestGetGroups:
    def test_returns_validated_groups(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        client.get_groups.return_value = [{"id": "g1", "name": "Redacteuren"}]

        groups = repo.get_groups()

        assert [g.name for g in groups] == ["Redacteuren"]

    def test_keycloak_error_is_translated(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        client.get_groups.side_effect = KeycloakError(error_message="boom")

        with pytest.raises(HTTPException) as ei:
            repo.get_groups()

        assert ei.value.status_code == 502


class TestGetGroupMembers:
    def test_returns_validated_members(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        client.get_group_members.return_value = [_keycloak_user_dict()]

        members = repo.get_group_members("g1")

        assert [m.id for m in members] == ["u1"]
        client.get_group_members.assert_called_once_with("g1")

    def test_keycloak_error_is_translated(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        client.get_group_members.side_effect = KeycloakError(error_message="boom")

        with pytest.raises(HTTPException):
            repo.get_group_members("g1")


class TestUpdateUser:
    def test_applies_the_payload_and_returns_the_refreshed_user(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        # get_user is called twice: once to build the update payload from
        # the current state, once more after the update to return the fresh
        # copy -- give both calls a value.
        client.get_user.return_value = _keycloak_user_dict()

        user = repo.update_user("u1", KeycloakUserUpdate(first_name="Nieuwe naam"))

        assert user.id == "u1"
        client.update_user.assert_called_once()
        called_user_id, payload = client.update_user.call_args[0]
        assert called_user_id == "u1"
        assert payload["firstName"] == "Nieuwe naam"

    def test_keycloak_error_is_translated(self, monkeypatch):
        repo, client = _make_repo(monkeypatch)
        client.get_user.side_effect = KeycloakError(error_message="boom")

        with pytest.raises(HTTPException):
            repo.update_user("u1", KeycloakUserUpdate(first_name="X"))


class TestCreateUserSuccess:
    def test_creates_and_returns_the_new_user(self, monkeypatch):
        from app.services.keycloak.schemas import KeycloakUserNew

        repo, client = _make_repo(monkeypatch)
        client.create_user.return_value = "u1"
        client.get_user.return_value = _keycloak_user_dict()

        user = repo.create_user(
            KeycloakUserNew(username="nieuw@example.com", first_name="N", last_name="I")
        )

        assert user.id == "u1"
        client.create_user.assert_called_once()

    def test_a_plain_keycloak_error_falls_through_to_the_generic_handler(self, monkeypatch):
        # KeycloakPostError is a subclass of KeycloakError, so `except
        # KeycloakPostError` must not accidentally also catch a plain
        # KeycloakError -- it should fall through to the second except
        # clause and keep the error's own message, not "Unknown Post Error".
        from app.services.keycloak.schemas import KeycloakUserNew

        repo, client = _make_repo(monkeypatch)
        client.create_user.side_effect = KeycloakError(error_message="boom")

        with pytest.raises(HTTPException) as ei:
            repo.create_user(
                KeycloakUserNew(username="nieuw@example.com", first_name="N", last_name="I")
            )

        # The raw Keycloak text ("boom") is logged, never returned to the caller.
        assert ei.value.detail == KEYCLOAK_REQUEST_FAILED
        assert ei.value.detail != "Unknown Post Error"

    def test_a_post_error_thats_neither_conflict_nor_invalid_email_is_unknown(self, monkeypatch):
        from app.services.keycloak.schemas import KeycloakUserNew

        repo, client = _make_repo(monkeypatch)
        client.create_user.side_effect = KeycloakPostError(
            error_message="server exploded", response_code=500
        )

        with pytest.raises(HTTPException) as ei:
            repo.create_user(
                KeycloakUserNew(username="nieuw@example.com", first_name="N", last_name="I")
            )

        assert ei.value.detail == "Unknown Post Error"


class TestErrStatusResolution:
    def test_an_explicit_error_code_wins_over_the_error_response_code(self, monkeypatch):
        repo, _ = _make_repo(monkeypatch)

        with pytest.raises(HTTPException) as ei:
            repo.__err__(KeycloakError(error_message="boom", response_code=418), error_code=403)

        assert ei.value.status_code == 403

    def test_a_string_response_code_is_converted_to_int(self, monkeypatch):
        repo, _ = _make_repo(monkeypatch)

        with pytest.raises(HTTPException) as ei:
            repo.__err__(
                KeycloakError(
                    error_message="boom",
                    response_code="409",  # ty:ignore[invalid-argument-type]
                )
            )

        assert ei.value.status_code == 409

    def test_an_unconvertible_response_code_falls_back_to_502(self, monkeypatch):
        repo, _ = _make_repo(monkeypatch)

        with pytest.raises(HTTPException) as ei:
            repo.__err__(
                KeycloakError(
                    error_message="boom",
                    response_code="not-a-number",  # ty:ignore[invalid-argument-type]
                )
            )

        assert ei.value.status_code == 502

    def test_an_out_of_range_response_code_falls_back_to_502(self, monkeypatch):
        repo, _ = _make_repo(monkeypatch)

        with pytest.raises(HTTPException) as ei:
            repo.__err__(KeycloakError(error_message="boom", response_code=9999))

        assert ei.value.status_code == 502
