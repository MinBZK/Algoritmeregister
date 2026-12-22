from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, status
from sqlalchemy import desc, select, text
from sqlalchemy.orm import Session, selectinload

from app import controllers, models, schemas
from app.controllers.precomputed_values import calc_highlighted_algorithms
from app.controllers.smart_search import perform_smart_search, perform_suggestion_search
from app.controllers.vector_search import search_similar
from app.core.settings import Settings
from app.crud.organisation import OrganisationRepository
from app.middleware.authorisation.schemas import State
from app.middleware.middleware import get_db
from app.schemas.misc import Language
from app.services.algoritme_version import db_list_to_python_list
from app.utils.logger import get_logger

router = APIRouter(responses={404: {"description": "Not found"}})
logger = get_logger(__name__)
env_settings = Settings()


@router.get("/algoritme/total-count")
def get_total_count(db: Annotated[Session, Depends(get_db)]) -> int:
    stmt = "SELECT count(id) FROM algoritme_version WHERE state = 'PUBLISHED' AND language='NLD'"
    return db.execute(text(stmt)).scalar_one()


@router.post(
    "/algoritme/{language}",
    response_model=schemas.AlgoritmeQueryResponse,
)
def get_all(
    algoritme_query: schemas.algoritme_version.AlgoritmeQuery,
    db: Annotated[Session, Depends(get_db)],
    language: Annotated[Language, Path(alias="language")],
) -> schemas.AlgoritmeQueryResponse:
    return perform_smart_search(algoritme_query, db, language)


@router.get(
    "/algoritme/{language}/similar/{lars}",
    response_model=schemas.AlgoritmeSimilarQueryResponse,
)
def get_similar(
    lars: str,
    db: Annotated[Session, Depends(get_db)],
    language: Annotated[Language, Path(alias="language")],
) -> schemas.AlgoritmeSimilarQueryResponse:
    return search_similar(
        lars,
        db,
        language,
        model=models.AlgoritmeVersion.embedding_nfi,
        min_score=45,
    )


@router.get("/suggestion/{language}/{search}", response_model=schemas.SearchSuggestionResponse)
def get_search_suggestion(
    db: Annotated[Session, Depends(get_db)],
    language: Annotated[Language, Path(alias="language")],
    search: str = "",
) -> schemas.SearchSuggestionResponse:
    return perform_suggestion_search(search, db, language)


@router.get(
    "/algoritme/{language}/{lars}",
    response_model=schemas.AlgoritmeVersionGetOne | None,
)
def get_one(
    lars: str,
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
    language: Annotated[Language, Path(alias="language")],
):
    if lars.startswith("C"):
        stmt = (
            select(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .where(
                models.Algoritme.lars == lars[1:],
                models.AlgoritmeVersion.preview_active,
                models.AlgoritmeVersion.language == language,
            )
            .options(
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            )
        )
        result = db.execute(stmt).scalars().first()

        background_tasks.add_task(
            controllers.disable_preview,
            lars=lars[1:],
            db=db,
            user="anonymous website visitor",
            reason=schemas.OperationEnum.preview_used,
        )
    else:
        stmt = (
            select(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .where(
                models.Algoritme.lars == lars,
                models.AlgoritmeVersion.state == State.PUBLISHED,
                models.AlgoritmeVersion.language == language,
            )
            .order_by(desc(models.AlgoritmeVersion.create_dt))
            .options(
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            )
        )
        result = db.execute(stmt).scalars().first()

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kan algoritme niet vinden.",
        )

    result = db_list_to_python_list(result)
    algoritme = schemas.AlgoritmeVersionGetOne.model_validate(result)
    # Resolved here so the detail page can emit rel=canonical without a second
    # round trip. One organisation, so one CTE row.
    algoritme.hierarchy_path = (
        OrganisationRepository(db).get_hierarchy_paths([algoritme.org_id]).get(algoritme.org_id, "")
    )
    return algoritme


@router.get(
    "/highlighted/{language}",
    response_model=list[schemas.HighlightedAlgorithmResponse],
)
def get_highlighted(
    db: Annotated[Session, Depends(get_db)],
    language: Annotated[Language, Path(alias="language")],
) -> list[schemas.HighlightedAlgorithmResponse]:
    return calc_highlighted_algorithms(db, language)
