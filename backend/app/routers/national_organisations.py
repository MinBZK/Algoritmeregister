from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app import crud as repositories
from app import schemas
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.middleware.middleware import get_db
from app.schemas.misc import Language

router = APIRouter(tags=["Dashboard"])


@router.get(
    "/algorithm/national-organisations/{lang}",
    response_model=list[schemas.NationalOrganisationsCount],
    dependencies=[Depends(Authoriser(AuthType.BaseOnly))],
)
def get_national_organisations(
    db: Annotated[Session, Depends(get_db)],
    lang: Annotated[Language, Path()],
):
    org_repo = repositories.OrganisationRepository(db)
    return org_repo.get_overview_published_nat_org(lang)
