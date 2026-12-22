from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app import controllers, schemas
from app import crud as repositories
from app.core.org_name_mapping import org_name_mapping
from app.middleware.middleware import get_db
from app.schemas.misc import Language

router = APIRouter()


@router.post("/organisation/{language}")
def get_some_orgs_overview(
    query: schemas.OrganisationQuery,
    db: Annotated[Session, Depends(get_db)],
    language: Annotated[Language, Path(alias="language")],
) -> schemas.OrganisationQueryResponse:
    return controllers.get_orgs_by_query(db, query, language)


@router.get("/organisation-count/{language}")
def get_orgs_count(
    db: Annotated[Session, Depends(get_db)],
    language: Annotated[Language, Path(alias="language")],
) -> int:
    return controllers.get_orgs_count(db, language)


@router.get("/organisation/{org_code}")
def get_org_id_by_org_code(
    db: Annotated[Session, Depends(get_db)],
    org_code: Annotated[str, Path(alias="org_code")],
) -> schemas.OrganisationCodeResponse:
    return controllers.get_org_id_by_org_code(db, org_code)


@router.get("/organisation-relation/{org_id}")
def get_org_relation_based_on_org_id(
    db: Annotated[Session, Depends(get_db)],
    org_id: Annotated[str, Path(alias="org_id")],
) -> schemas.OrganisationRelationResponse:
    return controllers.get_org_relation_based_on_org_id(db, org_id)


@router.get("/organisation-child-relation/{language}/{org_id}")
def get_org_child_relation_based_on_org_id(
    db: Annotated[Session, Depends(get_db)],
    language: Annotated[Language, Path(alias="language")],
    org_id: Annotated[str, Path(alias="org_id")],
) -> schemas.OrganisationChildRelationResponse:
    return controllers.get_org_child_relation_based_on_org_id(db, language, org_id)


@router.get("/organisation/{language}/{search}")
def get_elaborate_organisation(
    db: Annotated[Session, Depends(get_db)],
    language: Annotated[Language, Path(alias="language")],
    search: str = "",
) -> schemas.OrganisationSearchSuggestionResponse | None:
    org_repo = repositories.OrganisationRepository(db)
    results = org_repo.get_overview_by_lang(language)
    organisation_details = [
        schemas.OrganisationMappingResult(
            code=result.code,
            name=result.name,
            org_id=result.org_id,
            show_page=result.show_page,
            count=result.count,
        )
        for result in results
        if result.name and search.lower() in result.name.lower()
    ]
    results_from_mapping = org_name_mapping.get(language, {}).get(search.lower(), {})

    if results_from_mapping:
        mapped_code = results_from_mapping["code"]
        mapped_name = results_from_mapping["name"]
        full_org = next((r for r in results if r.code == mapped_code), None)
        mapped_org = schemas.OrganisationMappingResult(
            name=mapped_name,
            code=mapped_code,
            org_id=full_org.org_id if full_org else None,
            show_page=full_org.show_page if full_org else None,
            count=full_org.count if full_org else None,
        )
        return schemas.OrganisationSearchSuggestionResponse(organisations=[mapped_org])
    elif organisation_details:
        return schemas.OrganisationSearchSuggestionResponse(organisations=organisation_details)
