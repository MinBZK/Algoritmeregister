import os
import re
import time
from functools import lru_cache

from app.core.layouts.types import LayoutJson
from app.schemas.config.types import SchemaJson, SchemaProperty


def get_ttl_hash(seconds=3600):
    """Returns a new value for each interval in `seconds`. Allows resetting of cache, giving an effective TTL of
    `seconds`"""
    return round(time.time() / seconds)


@lru_cache(maxsize=1)
def collect_structure_data(
    ttl_hash=None,
) -> tuple[dict[str, dict[str, SchemaProperty]], dict[str, LayoutJson]]:
    del ttl_hash

    version_pattern = re.compile(r"v\d_\d[a-z]?")
    filenames = [item for item in os.listdir("app/schemas/config") if version_pattern.match(item)]

    versions = [f[1:-5].replace("_", ".") for f in filenames]

    schemas: dict[str, dict[str, SchemaProperty]] = {}
    layouts: dict[str, LayoutJson] = {}
    for v, f in zip(versions, filenames, strict=False):
        filename = f"app/schemas/config/{f}"
        with open(filename, encoding="utf-8") as file:
            schemas[v] = SchemaJson.model_validate_json(file.read()).properties

        filename = f"app/core/layouts/{f}"
        with open(filename, encoding="utf-8") as file:
            layouts[v] = LayoutJson.model_validate_json(file.read())

    return schemas, layouts
