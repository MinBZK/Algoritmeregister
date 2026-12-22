from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.controllers import (
    generate_download_file,
    generate_pdf_download,
    generate_word_download,
)
from app.crud.algoritme import AlgoritmeRepository
from app.crud.organisation import OrganisationRepository
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.middleware.keycloak_authenticator import get_current_user
from app.middleware.middleware import get_db
from app.services.keycloak import KeycloakUser

router = APIRouter(prefix="/downloads", tags=["Downloads"])


@router.get(
    "/organizations/{organisation_id}",
    response_class=FileResponse,
    dependencies=[Depends(Authoriser(AuthType.OrgOnly))],
)
def get_file_many(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    as_org: Annotated[str, Path(alias="organisation_id")],
    filetype: Annotated[str, Query(alias="filetype")],
):
    if not filetype or filetype == "word":
        return generate_word_download(db, org_name=as_org)
    if filetype == "excel":
        return generate_download_file(db, org_name=as_org, which_version="latest")
    if filetype == "pdf":
        return generate_pdf_download(db, org_name=as_org)


@router.get(
    "/organizations/{organisation_id}/algorithms/{algorithm_id}",
    response_class=FileResponse,
    dependencies=[Depends(Authoriser(AuthType.OrgOnly))],
)
def get_file_one(
    db: Annotated[Session, Depends(get_db)],
    lars: Annotated[str, Path(alias="algorithm_id")],
    as_org: Annotated[str, Path(alias="organisation_id")],
    filetype: Annotated[str, Query(alias="filetype")],
):
    org_repo = OrganisationRepository(db)
    org = org_repo.get_by_org_id(as_org)
    algoritme_repo = AlgoritmeRepository(db)
    algoritme = algoritme_repo.get_by_lars(lars)
    if not org or not algoritme or algoritme.owner != org.org_id:
        raise HTTPException(404)
    if not filetype or filetype == "word":
        return generate_word_download(db, lars=lars)
    if filetype == "excel":
        return generate_download_file(db, lars=lars, which_version="latest")
    if filetype == "pdf":
        return generate_pdf_download(db, lars=lars)
