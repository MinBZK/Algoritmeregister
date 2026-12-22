from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app import controllers
from app.middleware.middleware import get_db
from app.schemas.misc import Language

router = APIRouter()


@router.get("/precomputed/{language}")
def get_precomputed_values(
    db: Annotated[Session, Depends(get_db)],
    language: Annotated[Language, Path(alias="language")],
):
    return controllers.get_precomputed_values_by_lang(db, language)
