from pydantic import ValidationError


class NotAListError(Exception):
    pass


class UnreadableAttributesError(Exception):
    """Keycloak returned a user whose ``attributes`` block is not a mapping.

    Deliberately raised instead of falling back to an empty role list: these
    roles are written straight back to Keycloak on update (see
    ``KeycloakPayloadMaker.update_user``), so defaulting to ``[]`` would
    silently strip a user's permissions. A missing or null ``attributes`` is
    not an error -- that user simply has none.
    """


class NotValidError(Exception):
    def __init__(self, obj: object, error: ValidationError):
        if isinstance(obj, list) and len(obj) >= 1:
            keys = ", ".join(obj[0].keys()) if isinstance(obj[0], dict) else str(obj[0])
        elif isinstance(obj, dict):
            keys = ", ".join(str(k) for k in obj)
        else:
            keys = str(obj)

        wrong_keys: list[str] = [".".join(str(part) for part in e["loc"]) for e in error.errors()]
        super().__init__(
            error.__str__()
            + "\n\nAvailable keys from object: "
            + keys
            + "\n\nWrong key in validation: "
            + ", ".join(wrong_keys)
        )
