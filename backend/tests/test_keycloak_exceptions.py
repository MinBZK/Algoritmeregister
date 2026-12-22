"""NotValidError.__init__ used `error.raw_errors`, a Pydantic v1 attribute
that does not exist on Pydantic v2's ValidationError (this repo pins 2.13) --
so any real validation failure through KeycloakValidator crashed with an
unrelated AttributeError instead of raising this error. Uncovered until now,
which is exactly why nobody had noticed. Fixed to use `.errors()`.
"""

from pydantic import BaseModel, ValidationError

from app.services.keycloak._exceptions import NotValidError


class _Model(BaseModel):
    id: str
    name: str


def _validation_error() -> ValidationError:
    try:
        _Model(name=123)  # ty:ignore[missing-argument,invalid-argument-type]
    except ValidationError as e:
        return e
    raise AssertionError("expected a ValidationError")


class TestNotValidError:
    def test_lists_the_pydantic_error_locations(self):
        error = NotValidError({"name": 123}, _validation_error())

        assert "id" in str(error)
        assert "name" in str(error)

    def test_reports_available_keys_from_a_dict(self):
        error = NotValidError({"name": 123, "extra": "x"}, _validation_error())

        assert "name, extra" in str(error)

    def test_reports_available_keys_from_a_list_of_dicts(self):
        error = NotValidError([{"name": 123}], _validation_error())

        assert "Available keys from object: name" in str(error)

    def test_falls_back_to_str_for_a_non_dict_list_item(self):
        error = NotValidError(["not-a-dict"], _validation_error())

        assert "Available keys from object: not-a-dict" in str(error)

    def test_falls_back_to_str_for_an_empty_list(self):
        error = NotValidError([], _validation_error())

        assert "Available keys from object: []" in str(error)

    def test_falls_back_to_str_for_anything_else(self):
        error = NotValidError(None, _validation_error())

        assert "Available keys from object: None" in str(error)
