import pathlib
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, status

from app import schemas
from app.controllers import get_template_by_id, get_template_summary
from app.schemas.misc import Language

router = APIRouter()

_TEMPLATE_ROOT = "app/data/templates"


def _require_version(standard_version: str) -> None:
    """The version segment is attacker-controlled. Anything that is not a known
    template-version directory gets a 404, so a non-numeric value (``int`` would
    raise) or an unknown one (``os.listdir`` would raise) can no longer surface
    as a 500. ``int()`` succeeds only on digits-and-dots, so the value reaching
    ``os.path.join`` never contains a path separator -- no traversal."""
    try:
        version_int = int(standard_version.replace(".", ""))
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "UNKNOWN_VERSION")
    if version_int < 10:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ONLY_VERSION_1.0_AND_HIGHER_IS_AVAILABLE")
    if not pathlib.Path(_TEMPLATE_ROOT, standard_version).is_dir():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "UNKNOWN_VERSION")


@router.get(
    "/templates/{standard_version}/{language}",
    response_model=list[schemas.StandardSupplier],
)
def get_template_list(
    standard_version: Annotated[str, Path(alias="standard_version")],
    language: Annotated[Language, Path(alias="language")],
):
    _require_version(standard_version)
    return get_template_summary(language, standard_version)


@router.get(
    "/templates/{standard_version}/{language}/{id}",
    response_model=schemas.AlgoritmeVersionTemplate | None,
)
def get_one_template(
    standard_version: Annotated[str, Path(alias="standard_version")],
    language: Annotated[Language, Path(alias="language")],
    id: Annotated[str, Path(alias="id")],
):
    _require_version(standard_version)
    return get_template_by_id(standard_version, id, language)
