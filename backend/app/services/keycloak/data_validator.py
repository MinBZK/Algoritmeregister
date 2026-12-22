from collections.abc import Mapping

from fastapi import HTTPException
from pydantic import ValidationError

from app.utils.logger import get_logger

from . import NotAListError, NotValidError, UnreadableAttributesError
from .schemas import KeycloakGroup, KeycloakUser, KeycloakUserFromRepo

logger = get_logger(__name__)


class KeycloakValidator:
    """Turns raw Keycloak API output into our own schemas.

    Everything arriving here is unvalidated JSON from an external system, so the
    inputs are typed ``object`` and narrowed here; the schemas do the actual
    validating and raise on anything that does not fit.
    """

    @staticmethod
    def _as_mapping(obj: object) -> Mapping[str, object]:
        return obj if isinstance(obj, Mapping) else {}

    @staticmethod
    def _as_list(obj: object) -> list[object]:
        if not isinstance(obj, list):
            raise NotAListError
        return obj

    @classmethod
    def _attributes(cls, user: Mapping[str, object]) -> Mapping[str, object]:
        """The nested block holding this user's ``roles`` and ``groups``.

        Absent or null means the user has none. Any other shape is unreadable
        and raises, because these roles are written back to Keycloak on update.
        """
        attributes = user.get("attributes")
        if attributes is None:
            return {}
        if not isinstance(attributes, Mapping):
            raise UnreadableAttributesError(
                f"Keycloak returned attributes of type {type(attributes).__name__}, "
                "expected an object."
            )
        return attributes

    @classmethod
    def user(cls, user: object) -> KeycloakUserFromRepo:
        fields = cls._as_mapping(user)
        attributes = cls._attributes(fields)
        try:
            return KeycloakUserFromRepo.model_validate(
                {
                    "username": fields.get("username"),
                    "roles": attributes.get("roles", []),
                    "groups": attributes.get("groups", []),
                    "id": fields.get("id"),
                    "first_name": fields.get("firstName", "Onbekende voornaam"),
                    "last_name": fields.get("lastName", "Onbekende achternaam"),
                    "created_at": fields.get("createdTimestamp"),
                }
            )
        except ValidationError as e:
            raise NotValidError(user, e)

    @classmethod
    def user_from_token(cls, user: object) -> KeycloakUser:
        """
        The token has a different structure, needs its own validator
        """
        fields = cls._as_mapping(user)
        try:
            return KeycloakUser.model_validate(
                {
                    "username": fields.get("preferred_username"),
                    "roles": fields.get("roles", []),
                    "groups": fields.get("groups", []),
                    "id": fields.get("sub"),
                    "first_name": fields.get("given_name", "Onbekende voornaam"),
                    "last_name": fields.get("family_name", "Onbekende achternaam"),
                }
            )
        except ValidationError as e:
            raise NotValidError(user, e)

    @classmethod
    def count(cls, count: object) -> int:
        if isinstance(count, int | float):
            return int(count)
        if isinstance(count, str):
            try:
                return int(count)
            except ValueError:
                raise HTTPException(424)
        raise HTTPException(424)

    @classmethod
    def users(cls, users: object) -> list[KeycloakUserFromRepo]:
        return [cls.user(u) for u in cls._as_list(users)]

    @classmethod
    def group(cls, group: object) -> KeycloakGroup:
        fields = cls._as_mapping(group)
        try:
            return KeycloakGroup.model_validate(
                {"name": fields.get("name"), "id": fields.get("id")}
            )
        except ValidationError as e:
            raise NotValidError(group, e)

    @classmethod
    def groups(cls, groups: object) -> list[KeycloakGroup]:
        return [cls.group(g) for g in cls._as_list(groups)]
