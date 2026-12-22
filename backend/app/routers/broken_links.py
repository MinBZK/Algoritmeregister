from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app import crud as repositories
from app.domain.enums import BrokenLinkSource
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.middleware.middleware import get_db
from app.schemas.broken_links import BrokenLink
from app.schemas.misc import Language

router = APIRouter(tags=["Dashboard"])


@router.get(
    "/broken-links/{language}",
    response_model=list[BrokenLink],
    dependencies=[Depends(Authoriser(AuthType.BaseOnly))],
)
def get_broken_links(
    db: Annotated[Session, Depends(get_db)],
    language: Annotated[Language, Path(alias="language")],
    source: Annotated[BrokenLinkSource, Query()] = BrokenLinkSource.algoritmeregister,
) -> list[BrokenLink]:
    brokenlink_repo = repositories.BrokenLinksRepository(db)
    return brokenlink_repo.get_newest_batch_by_lang(language, source)
