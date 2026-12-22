import asyncio
import io
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app import schemas
from app.controllers import generate_download_file
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.crud.organisation import OrganisationRepository
from app.crud.organisation_details import OrganisationDetailsRepository
from app.middleware.authorisation.schemas import State
from app.middleware.middleware import get_db
from app.public_rate_limiter import public_limiter
from app.schemas.misc import Language

router = APIRouter()
_download_semaphore = asyncio.Semaphore(2)

PUBLIC_DOWNLOAD_RATE_LIMIT = "3/minute"
ERR_INVALID_FILETYPE = "Filetype must be excel or csv"
ERR_RATE_LIMITED = "Try again later."


async def _guarded_download(db: Session, lang: Language, filetype: str, **options):
    if filetype not in ["excel", "csv"]:
        raise HTTPException(
            status_code=400,
            detail=ERR_INVALID_FILETYPE,
        )
    if _download_semaphore.locked():
        raise HTTPException(
            status_code=503,
            detail=ERR_RATE_LIMITED,
        )
    async with _download_semaphore:
        return await run_in_threadpool(
            generate_download_file, db, lang, file_type=filetype, **options
        )


@router.get(
    "/downloads/{language}",
    response_class=FileResponse,
)
@public_limiter.limit(PUBLIC_DOWNLOAD_RATE_LIMIT)
async def get_file_all(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    lang: Annotated[Language, Path(alias="language")],
    filetype: Annotated[Literal["excel", "csv"], Query(alias="filetype")],
):
    return await _guarded_download(db, lang, filetype, which_version="published")


@router.post(
    "/downloads/{language}",
    response_class=FileResponse,
)
@public_limiter.limit(PUBLIC_DOWNLOAD_RATE_LIMIT)
async def get_file_selection(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    lang: Annotated[Language, Path(alias="language")],
    filetype: Annotated[Literal["excel", "csv"], Query(alias="filetype")],
    search: schemas.algoritme_version.AlgoritmeQuery,
):
    """What a search on the algoritmes page shows, on all of its pages."""
    return await _guarded_download(db, lang, filetype, which_version="published", search=search)


@router.get(
    "/downloads/history/{language}",
    response_class=FileResponse,
)
@public_limiter.limit(PUBLIC_DOWNLOAD_RATE_LIMIT)
async def get_file_all_published_history(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    lang: Annotated[Language, Path(alias="language")],
    filetype: Annotated[Literal["excel", "csv"], Query(alias="filetype")],
):
    return await _guarded_download(db, lang, filetype, which_version="published_history")


@router.post(
    "/downloads/history/{language}",
    response_class=FileResponse,
)
@public_limiter.limit(PUBLIC_DOWNLOAD_RATE_LIMIT)
async def get_file_selection_published_history(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    lang: Annotated[Language, Path(alias="language")],
    filetype: Annotated[Literal["excel", "csv"], Query(alias="filetype")],
    search: schemas.algoritme_version.AlgoritmeQuery,
):
    """Every published version of the algorithms that search finds."""
    return await _guarded_download(
        db, lang, filetype, which_version="published_history", search=search
    )


@router.get(
    "/downloads/algorithms/{algorithm_id}/{language}",
    response_class=FileResponse,
)
@public_limiter.limit(PUBLIC_DOWNLOAD_RATE_LIMIT)
async def get_file_one(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    lars: Annotated[str, Path(alias="algorithm_id")],
    lang: Annotated[Language, Path(alias="language")],
    filetype: Annotated[Literal["excel", "csv"], Query(alias="filetype")],
):
    return await _guarded_download(db, lang, filetype, lars=lars, which_version="published")


@router.get(
    "/downloads/history/algorithms/{algorithm_id}/{language}",
    response_class=FileResponse,
)
@public_limiter.limit(PUBLIC_DOWNLOAD_RATE_LIMIT)
async def get_file_one_published_history(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    lars: Annotated[str, Path(alias="algorithm_id")],
    lang: Annotated[Language, Path(alias="language")],
    filetype: Annotated[Literal["excel", "csv"], Query(alias="filetype")],
):
    return await _guarded_download(db, lang, filetype, lars=lars, which_version="published_history")


@router.get(
    "/downloads/site-data/json",
    response_model=schemas.SiteData,
)
@public_limiter.limit(PUBLIC_DOWNLOAD_RATE_LIMIT)
def export_site_data_json(request: Request, db: Annotated[Session, Depends(get_db)]):
    org_details_repo = OrganisationDetailsRepository(db)
    algo_version_repo = AlgoritmeVersionRepository(db)

    algos = algo_version_repo.get_all_published()
    first_published = {
        row.algoritme_id: row.create_dt
        for row in algo_version_repo.get_all_published_first_version()
    }
    parsed_algos = [
        schemas.AlgoritmeVersionExport(
            **algo.model_dump(), first_publication_dt=first_published.get(algo.algoritme_id)
        )
        for algo in algos
        if algo.owner != "sandbox"
    ]
    published_owners = list({algo.owner for algo in algos if algo.state == State.PUBLISHED})

    org_details = org_details_repo.get_all()
    register_data = OrganisationRepository(db).get_register_data()
    no_register_data = schemas.OrganisationRegisterData()

    # Include the ancestors of every publishing organisation, so the export
    # carries the whole parent-child tree the organisation filter shows.
    parent_of = {org_id: data.parent_id for org_id, data in register_data.items()}
    exported_org_ids = set(published_owners)
    for org_id in published_owners:
        parent_id = parent_of.get(org_id)
        while parent_id and parent_id not in exported_org_ids:
            exported_org_ids.add(parent_id)
            parent_id = parent_of.get(parent_id)

    parsed_org_details = []
    for org_detail in org_details:
        if org_detail.code == "sandbox":
            continue
        if org_detail.org_id not in exported_org_ids:
            continue
        if not org_detail.show_page:
            org_detail.about = None
            org_detail.contact_info = None
        parsed_org_detail = schemas.OrganisationDetailsExport(
            **{
                **org_detail.model_dump(),
                **register_data.get(org_detail.org_id, no_register_data).model_dump(),
            }
        )
        parsed_org_details.append(parsed_org_detail)

    site_data = schemas.SiteData(
        algoritme_versions=parsed_algos, organisation_details=parsed_org_details
    )
    site_data_json = jsonable_encoder(site_data)

    stream = io.BytesIO()
    stream.write(json.dumps(site_data_json).encode())
    response = StreamingResponse(iter([stream.getvalue()]), media_type="json")

    response.headers["Content-Disposition"] = "attachment; filename=pub_data.json"

    return response
