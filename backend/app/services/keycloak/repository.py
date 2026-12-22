from abc import ABC
from typing import NoReturn, TypedDict

from fastapi import HTTPException
from keycloak import (
    KeycloakAdmin,
    KeycloakConnectionError,
    KeycloakError,
    KeycloakPostError,
)

from app.utils.logger import get_logger

from .data_validator import KeycloakValidator
from .payload_maker import KeycloakPayloadMaker
from .schemas import (
    KeycloakGroup,
    KeycloakUser,
    KeycloakUserFromRepo,
    KeycloakUserNew,
    KeycloakUserUpdate,
)

logger = get_logger(__name__)

# What a caller sees when a Keycloak admin call fails. The raw Keycloak error and the
# internal admin URL go to the log only.
KEYCLOAK_UNREACHABLE = "KEYCLOAK_UNREACHABLE"
KEYCLOAK_REQUEST_FAILED = "KEYCLOAK_REQUEST_FAILED"


class ConnectionSettings(TypedDict):
    realm_name: str
    server_url: str
    client_id: str
    client_secret_key: str


class KeycloakRepository(ABC):
    def __init__(self, settings: ConnectionSettings):
        """
        Initiating takes a long time (100ms)
        """
        self._server_url = settings["server_url"]
        try:
            self.client = KeycloakAdmin(**settings)
        except KeycloakConnectionError:
            hint = self._unreachable_hint()
            logger.exception("Keycloak connection failed on init | %s", hint)
            raise HTTPException(424, detail=KEYCLOAK_UNREACHABLE)
        self.validate = KeycloakValidator()
        self.make_payload = KeycloakPayloadMaker()

    def _unreachable_hint(self) -> str:
        return (
            f"Cannot reach Keycloak admin API at {self._server_url} "
            "(KEYCLOAK_API_URI). If this host is on an internal network, "
            "check that your VPN connection is active."
        )

    def __err__(
        self,
        error: KeycloakError,
        msg: str | None = None,
        error_code: int | None = None,
    ) -> NoReturn:
        if isinstance(error, KeycloakConnectionError):
            hint = self._unreachable_hint()
            logger.exception("Keycloak unreachable | %s", hint)
            raise HTTPException(status_code=424, detail=KEYCLOAK_UNREACHABLE)

        status = error_code
        if status is None:
            rc = getattr(error, "response_code", None)
            if isinstance(rc, int):
                status = rc
            elif rc is not None:
                try:
                    status = int(rc)
                except (TypeError, ValueError):
                    status = None
        if status is None or not (100 <= status <= 599):
            status = 502

        raw = str(error.error_message) if getattr(error, "error_message", None) else repr(error)
        logger.error("Keycloak request failed | HTTP %s | %s", status, raw)
        # A caller-facing code (NOT_UNIQUE_USERNAME, INVALID_EMAIL) is passed on as is;
        # anything else becomes a generic code.
        raise HTTPException(status_code=status, detail=msg or KEYCLOAK_REQUEST_FAILED)

    def get_all(self, **kwargs) -> list[KeycloakUserFromRepo]:
        query = self.make_payload.kwargs_to_query(**kwargs) if kwargs else {}
        try:
            users = self.client.get_users(query)
        except KeycloakError as e:
            self.__err__(e)
        return self.validate.users(users)

    def get_count(self, **kwargs) -> int:
        query = self.make_payload.kwargs_to_query(**kwargs) if kwargs else {}
        try:
            count = self.client.users_count(query)
        except KeycloakError as e:
            self.__err__(e)
        return self.validate.count(count)

    def get_user(self, user_id: str) -> KeycloakUser:
        try:
            user = self.client.get_user(user_id)
        except KeycloakError as e:
            self.__err__(e)
        return self.validate.user(user)

    def get_groups(self) -> list[KeycloakGroup]:
        """
        Gets the groups registered in Keycloak.
        """
        try:
            groups = self.client.get_groups()
        except KeycloakError as e:
            self.__err__(e)
        return self.validate.groups(groups)

    def get_group_members(self, group_id: str) -> list[KeycloakUserFromRepo]:
        """
        Gets the members of a groups registered in Keycloak.
        """
        try:
            members = self.client.get_group_members(group_id)
        except KeycloakError as e:
            self.__err__(e)
        return self.validate.users(members)

    def update_user(
        self,
        user_id: str,
        update_values: KeycloakUserUpdate,
    ) -> KeycloakUser:
        try:
            user = self.client.get_user(user_id)
            validated_user = self.validate.user(user)
            payload = self.make_payload.update_user(validated_user, update_values)
            self.client.update_user(user_id, payload)
            updated_user = self.client.get_user(user_id)
        except KeycloakError as e:
            self.__err__(e)
        return self.validate.user(updated_user)

    def delete_user(self, user_id: str) -> None:
        try:
            self.client.delete_user(user_id)
        except KeycloakError as e:
            self.__err__(e)

    def create_user(self, new_user: KeycloakUserNew) -> KeycloakUser:
        try:
            payload = self.make_payload.new_user(new_user)
            user_id = self.client.create_user(payload)
            user = self.client.get_user(user_id)
        except KeycloakPostError as e:
            if e.response_code == 409:
                self.__err__(e, "NOT_UNIQUE_USERNAME")
            elif "error-invalid-email" in str(e.error_message):
                self.__err__(e, "INVALID_EMAIL")
            else:
                self.__err__(e, "Unknown Post Error")
        except KeycloakError as e:
            self.__err__(e)
        return self.validate.user(user)
