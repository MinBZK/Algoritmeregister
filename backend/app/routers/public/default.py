from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import models
from app.core.settings import Keycloak, Settings
from app.crud.ak_page import AkPageRepository
from app.middleware.authorisation.schemas import State
from app.middleware.middleware import get_db
from app.schemas.misc import Language
from app.utils.logger import get_logger

router = APIRouter()
logger = get_logger(__name__)
env_settings = Settings()


@router.get("/sitemap-urls")
def get_sitemap_urls(db: Annotated[Session, Depends(get_db)]):
    stmt = (
        select(models.Algoritme)
        .join(
            models.AlgoritmeVersion,
            models.Algoritme.id == models.AlgoritmeVersion.algoritme_id,
        )
        .where(
            models.AlgoritmeVersion.language == Language.NLD,
            models.AlgoritmeVersion.state == State.PUBLISHED,
        )
        .order_by(models.Algoritme.lars)
    )
    algorithms = db.execute(stmt).scalars().all()
    result_dict = []
    for algorithm in algorithms:
        algo_dict = {
            "loc": "/nl/algoritme/" + algorithm.lars,
            "lastmod": algorithm.create_dt,
            "changefreq": "daily",
        }
        result_dict.append(algo_dict)
    for entry in AkPageRepository(db).get_sitemap_entries():
        result_dict.append(
            {
                "loc": "/nl/algoritmekader" + ("" if entry.path == "/index" else entry.path),
                "lastmod": entry.lastmod,
                "changefreq": "daily",
            }
        )

    return result_dict


# async on purpose: a full threadpool must not fail the liveness probe.
@router.get("/health")
async def healthcheck() -> str:
    return "OK"


@router.get("/ready")
def readycheck(db: Annotated[Session, Depends(get_db)]) -> str:
    db.execute(text("SELECT 1"))
    return "OK"


@router.get("/config")
def get_config():
    """I cannot get variables in the frontend relating to differentiate between test, acc and prod"""
    settings = Keycloak()
    response = {
        "keycloak_uri": settings.keycloak_uri,
        "keycloak_realm": settings.keycloak_realm,
        "keycloak_client": settings.keycloak_client,
    }
    return response
