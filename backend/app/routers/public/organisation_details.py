from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app import controllers, schemas
from app.middleware.middleware import get_db
from app.schemas.misc import Language

router = APIRouter()


@router.get("/{org_id}/{language}", response_model=schemas.OrganisationDetailsPage)
def get_org_page_info(
    db: Annotated[Session, Depends(get_db)],
    org_id: Annotated[str, Path(alias="org_id")],
    lang: Annotated[Language, Path(alias="language")],
) -> schemas.OrganisationDetailsPage:
    """
    This endpoint is used for the organisation page on the public frontend
    """
    return controllers.get_org_page_info(db, org_id, lang)
