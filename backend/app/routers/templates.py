from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status

from app import schemas
from app.controllers import get_template_by_id, get_template_summary
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.schemas.misc import Language

router = APIRouter(prefix="/templates", tags=["Templates"])

output_schemas = schemas.get_all_output_schemas_union()


@router.get(
    "/{standard_version}/{language}",
    response_model=list[schemas.StandardSupplier],
    dependencies=[Depends(Authoriser(AuthType.BaseOnly))],
)
def get_template_list(
    standard_version: Annotated[str, Path(alias="standard_version")],
    language: Annotated[Language, Path(alias="language")],
):
    standard_version_int = int(standard_version.replace(".", ""))
    if standard_version_int < 10:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ONLY_VERSION_1.0_AND_HIGHER_IS_AVAILABLE",
        )
    return get_template_summary(language, standard_version)


@router.get(
    "/{standard_version}/{language}/{id}",
    response_model=schemas.AlgoritmeVersionTemplate | None,
    dependencies=[Depends(Authoriser(AuthType.BaseOnly))],
)
def get_one_template(
    standard_version: Annotated[str, Path(alias="standard_version")],
    language: Annotated[Language, Path(alias="language")],
    id: Annotated[str, Path(alias="id")],
):
    standard_version_int = int(standard_version.replace(".", ""))
    if standard_version_int < 10:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ONLY_VERSION_1.0_AND_HIGHER_IS_AVAILABLE",
        )
    return get_template_by_id(standard_version, id, language)
