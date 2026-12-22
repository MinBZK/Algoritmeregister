import enum
import json
import re
from datetime import datetime
from functools import cache, lru_cache
from types import UnionType
from typing import TYPE_CHECKING, Union, get_args, get_origin

if TYPE_CHECKING:
    from app.schemas.algoritme_version import AlgoritmeVersionDB

import httpx
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    create_model,
    field_validator,
)

from app.core.settings import Settings
from app.middleware.authorisation.schemas import State
from app.schemas.config.types import SchemaJson, SchemaProperty
from app.services.c3po import handle_c3po_exception
from app.utils.html import sanitize_string_fields, strip_html, strip_nested_html
from app.utils.logger import get_logger

from . import Language
from .c3po.reponse_in import SeverityLevel

logger = get_logger(__name__)
env_settings = Settings()


class AlgorithmBase(BaseModel):
    model_config = ConfigDict(from_attributes=True, validate_assignment=True)


def validate_max_length(cls, value, info: ValidationInfo):
    if not isinstance(value, str):
        return value

    field_name = info.field_name
    extra = cls.model_fields[field_name].json_schema_extra
    max_length = extra.get("max_length_without_html") if extra else None
    if not max_length:
        return value

    if len(strip_html(value)) > max_length:
        raise ValueError(f"{field_name} exceeds the maximum length of {max_length} characters.")
    return value


def strip_nested_fields(cls, value):
    # Top-level text belongs to html_validator, which keeps a field's allowed tags.
    return value if isinstance(value, str) else strip_nested_html(value)


def no_personal_email(cls, value, info: ValidationInfo):
    if not isinstance(value, str) or not value:
        return value

    field_name = info.field_name
    if field_name not in cls.model_fields:
        return value

    clean = value.strip().lower()

    if "@" in clean:
        local_part, _, domain = clean.partition("@")

        if not local_part or "." not in domain:
            raise ValueError("Invalid e-mail format")

        if "." in local_part:
            raise ValueError("Personal e-mail not allowed")
    return value


@cache
def get_c3po_client() -> httpx.Client:
    return httpx.Client()


def apply_c3po_rules(cls, value, info: ValidationInfo):
    if not isinstance(value, str) or not value:
        return value

    field_name = info.field_name
    if field_name not in cls.model_fields:
        return value

    rule_code = "BROKEN_LINKS"
    notify_critical_finding = False
    try:
        validation_results = get_c3po_client().post(
            f"{env_settings.c3po_url}/processing-request/",
            json={
                "payload": value,
                "rule_code": rule_code,
            },
        )
        validation_results.raise_for_status()
        rule_result = validation_results.json()["tasks"][0]
        notify_critical_finding = (
            rule_result["rule"]["severity_level"] == SeverityLevel.ERROR
            and rule_result["passed"] is False
        )
    except (httpx.ConnectError, httpx.HTTPStatusError) as e:
        handle_c3po_exception(e, rule_code)

    if notify_critical_finding:
        raise ValueError(
            f"One or more writing assistance checks failed with severity level "
            f"'{SeverityLevel.ERROR}'."
        )
    return value


def _get_versioned_name(name: str, version: str):
    model_name = version + "__" + name
    return model_name


def _get_schema_json(version: str):
    version_pattern = re.compile(r"v\d_\d[a-z]?")
    if not version_pattern.match(version):
        raise ValueError(
            f"_get_schema_json: version {version} does not match version_pattern. It checks for v\\d_\\d_\\d[a-z]?"
        )

    file_name = f"app/schemas/config/{version}.json"
    with open(file_name, encoding="utf-8") as file:
        json_data = json.load(file)
    data = SchemaJson.model_validate(json_data)
    return data


def _get_type_from_json_schema(properties: SchemaProperty, key: str, version: str):
    field_type = properties.type
    if field_type == "string":
        return str
    elif field_type == "enum" or field_type == "array":
        if properties.permitted_values:
            # make key from values: Text text -> becomes: text_text
            permitted_values_dict = {
                "_".join(v.split(" ")).lower(): v for v in properties.permitted_values
            }
            # make name from key: text_text -> becomes TextText
            enum_name = "Enum" + "".join([s.capitalize() for s in key.split("_")])

            versioned_name = _get_versioned_name(enum_name, version)
            dynamic_enum = enum.Enum(versioned_name, permitted_values_dict, type=str)  # ty:ignore[mismatched-type-name]

            if field_type == "enum":
                return dynamic_enum
            elif field_type == "array":
                return list[dynamic_enum]  # ty:ignore[invalid-type-form]
            else:
                raise ValueError(field_type)
        elif properties.recommended_items and field_type == "array":
            return list[str]
        elif properties.items:
            # Enter recursion, there is an object within an object.
            sub_properties = properties.items
            fields = _build_schema_fields(SchemaJson(properties=sub_properties), version)
            sub_schema_name = "Object" + "".join([s.capitalize() for s in key.split("_")])
            sub_schema = create_model(
                _get_versioned_name(sub_schema_name, version),
                **fields,
                __base__=AlgorithmBase,
            )
            return list[sub_schema]  # ty:ignore[invalid-type-form]
    else:
        raise ValueError(field_type)


def _get_prop_dict(field_props: SchemaProperty):
    field_dict = {
        "title": field_props.title,
        "score_weight": field_props.score_weight,
        "max_length_without_html": field_props.max_length,
        "max_items": field_props.max_items,
        "show_always": field_props.show_always,
        "help_text": field_props.help_text,
        "instructions": field_props.instructions,
        "example": field_props.example,
        "default": (...) if field_props.required else None,
        "field_type": field_props.type,
        "recommended_items": field_props.recommended_items,
        "allowed_html_tags": field_props.allowed_html_tags,
        "spellcheck": field_props.spellcheck,
    }

    return field_dict


def _build_schema_fields(data: SchemaJson, version: str):
    fields = {}
    for key in data.properties:
        prop_dict = _get_prop_dict(data.properties[key])
        field_props = Field(**prop_dict)
        field_type = _get_type_from_json_schema(data.properties[key], key, version)
        if not data.properties[key].required:
            field_type = field_type | None  # Make the field optional
        fields[key] = (field_type, field_props)
    return fields


def _get_algorithm_in_validators(schema: type[AlgorithmBase]):
    validators = {}
    max_length_fields = []
    string_fields = []

    for key, value in schema.model_fields.items():
        if value.annotation is str or (
            get_origin(value.annotation) in (Union, UnionType) and str in get_args(value.annotation)
        ):
            string_fields.append(key)

        add_max_length_validator = (
            value.json_schema_extra.get("max_length_without_html")
            if value.json_schema_extra
            else None
        )
        if add_max_length_validator:
            max_length_fields.append(key)

    if len(max_length_fields) > 0:
        validators["max_length_validator"] = field_validator(*max_length_fields)(
            validate_max_length
        )

    if len(string_fields) > 0:
        validators["html_validator"] = field_validator(*string_fields)(sanitize_string_fields)
        if env_settings.use_c3po:
            validators["c3po_validator"] = field_validator(*string_fields)(apply_c3po_rules)

    # Every field, so no container type can be missed: bare dict, TypedDict, tuple, sub-model.
    validators["nested_html_validator"] = field_validator(*schema.model_fields)(strip_nested_fields)

    if "contact_email" in string_fields:
        validators["email_validator"] = field_validator("contact_email")(no_personal_email)
    return validators


@lru_cache(maxsize=8)
def create_algorithm_base_schema(version: str):
    """Expected version format: v0_1"""
    data = _get_schema_json(version)
    fields = _build_schema_fields(data, version)

    schema_algorithm_base = create_model(
        "AlgorithmBase",
        **fields,
        __base__=AlgorithmBase,
    )
    return schema_algorithm_base


@lru_cache(maxsize=8)
def create_algorithm_in_schema(version: str):
    """Expected version format: v0_1"""
    base = create_algorithm_base_schema(version)
    validators = _get_algorithm_in_validators(base)

    schema_algorithm_in = create_model(
        "AlgorithmIn",
        __base__=base,
        __validators__=validators,
    )
    return schema_algorithm_in


@lru_cache(maxsize=8)
def create_algorithm_schema(version: str):
    """Expected version format: v0_1"""
    base = create_algorithm_base_schema(version)

    fields = {
        "lars": (str, ...),
        "create_dt": (datetime, ...),
        "language": (Language, ...),
        "state": (State, ...),
    }

    model_name = _get_versioned_name("Algorithm", version)
    algorithm = create_model(model_name, **fields, __base__=base)  # ty:ignore[no-matching-overload]
    return algorithm


def algoritme_version_db_to_algorithm_output(
    algo: "AlgoritmeVersionDB",
    api_version: str,
) -> AlgorithmBase:
    """Map internal DB schema to version-specific API output (e.g. publication_dt as str)."""
    output_schema = create_algorithm_schema(api_version)
    data = algo.model_dump()
    publication_dt = data.get("publication_dt")
    if isinstance(publication_dt, datetime):
        data["publication_dt"] = publication_dt.isoformat()
    return output_schema.model_validate(data)
