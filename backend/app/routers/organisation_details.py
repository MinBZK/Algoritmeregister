from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app import controllers, schemas
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.middleware.authorisation.schemas import Role
from app.middleware.middleware import get_db

router = APIRouter(tags=["Organisatiedetails"])


@router.get(
    "/organisation-details/{organisation_id}",
    response_model=schemas.OrganisationDetailsDB,
    dependencies=[Depends(Authoriser(AuthType.OrgRole, role=Role.OrgDetail))],
)
def get_org_detail(
    db: Annotated[Session, Depends(get_db)],
    as_org: Annotated[str, Path(alias="organisation_id")],
):
    return controllers.get_org_detail(db, as_org)


@router.put(
    "/organisation-details/{organisation_id}",
    response_model=schemas.OrganisationDetailsDB,
    dependencies=[Depends(Authoriser(AuthType.OrgRole, role=Role.OrgDetail))],
)
def put_org_detail(
    body: schemas.OrganisationDetailsUpdatable,
    db: Annotated[Session, Depends(get_db)],
    as_org: Annotated[str, Path(alias="organisation_id")],
):
    return controllers.update_org_details(db, as_org, body)
