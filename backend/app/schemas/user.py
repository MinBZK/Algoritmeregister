import logging

from pydantic import BaseModel, field_validator

from app.middleware.authorisation.schemas import Role
from app.schemas.organization import OrganisationConfig

logger = logging.getLogger(__name__)

_VALID_ROLE_VALUES = {role.value for role in Role}


class User(BaseModel):
    username: str
    first_name: str
    last_name: str
    roles: list[Role]
    organisations: list[OrganisationConfig]
    id: str

    @field_validator("roles", mode="before")
    @classmethod
    def _drop_unknown_roles(cls, value: object) -> object:
        """A Keycloak account can carry a non-role value in its ``roles`` attribute -- for
        example a group id kept there for a group-restricted user. Such a value is inert
        (organisation access is driven by ``groups``, read as plain strings), but the strict
        ``list[Role]`` typing would otherwise make one such account 500 the whole user list.
        Drop anything that is not a known Role and log it, rather than rejecting the record.
        """
        if not isinstance(value, list):
            return value
        kept = []
        for role in value:
            if isinstance(role, Role) or role in _VALID_ROLE_VALUES:
                kept.append(role)
            else:
                logger.warning("Ignoring unknown role %r on a user (not a valid Role).", role)
        return kept


class GetUsersResponse(BaseModel):
    users: list[User]
    count: int
