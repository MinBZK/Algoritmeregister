from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app import schemas
from app.crud import AlgoritmeVersionRepository, OrganisationDetailsRepository
from app.crud.organisation import OrganisationRepository
from app.domain.ar_content import AR_CONTENT_ALLOWED_TAGS, AR_CONTENT_SAFE_ATTRS
from app.schemas.misc import Language
from app.utils.html import sanitize_html


def _sanitize_org_rich_text(value: str | None) -> str | None:
    if not value:
        return value
    return sanitize_html(value, AR_CONTENT_ALLOWED_TAGS, AR_CONTENT_SAFE_ATTRS)


def get_org_page_info(db: Session, org_id: str, lang: Language) -> schemas.OrganisationDetailsPage:
    org_details_repo = OrganisationDetailsRepository(db)
    algoritme_version_repo = AlgoritmeVersionRepository(db)

    org_algorithms = algoritme_version_repo.get_published_by_org_by_lang(org_id, lang)
    # Every row here belongs to org_id, so this is one lookup, not one per row.
    # Leaving it unresolved would make the frontend emit a link without the
    # ancestor segment -- a second indexable URL for the same algorithm.
    hierarchy_path = OrganisationRepository(db).get_hierarchy_paths([org_id]).get(org_id, "")
    algoritme_versions = [
        schemas.AlgoritmeVersionQuery(**algo.model_dump(), hierarchy_path=hierarchy_path)
        for algo in org_algorithms
    ]

    org_details = org_details_repo.get_shown_by_org_id_by_lang(org_id, lang)
    if org_details:
        return schemas.OrganisationDetailsPage(
            **dict(org_details), algoritme_versions=algoritme_versions
        )

    org_config = org_details_repo.get_org_configs_by_org_id_by_lang(org_id, lang)
    if not org_config:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ORG_NOT_FOUND")

    return schemas.OrganisationDetailsPage(
        name=org_config.name,
        show_page=org_config.show_page,
        algoritme_versions=algoritme_versions,
    )


def get_org_detail(db: Session, as_org: str) -> schemas.OrganisationDetailsDB:
    org_detail_repo = OrganisationDetailsRepository(db)
    org_repo = OrganisationRepository(db)
    org = org_repo.get_by_org_id(as_org)
    if not org:
        raise HTTPException(404)
    org_detail = org_detail_repo.get_by_org_id_by_lang(org.id, Language.NLD)
    return schemas.OrganisationDetailsDB.model_validate(org_detail)


def update_org_details(
    db: Session,
    as_org: str,
    organisation_detail: schemas.OrganisationDetailsUpdatable,
) -> schemas.OrganisationDetailsDB:
    org_detail_repo = OrganisationDetailsRepository(db)
    org_repo = OrganisationRepository(db)
    org = org_repo.get_by_org_id(as_org)
    if not org:
        raise HTTPException(404)
    org_detail = org_detail_repo.get_by_org_id_by_lang(org.id, Language.NLD)
    if not org_detail:
        raise HTTPException(404)

    org_detail_in = schemas.OrganisationDetailsIn.model_validate(org_detail)
    org_detail_in.about = _sanitize_org_rich_text(organisation_detail.about)
    org_detail_in.contact_info = _sanitize_org_rich_text(organisation_detail.contact_info)
    filtered_data = org_detail_in.model_dump(exclude={"show_page", "code", "type", "org_id"})
    record = org_detail_repo.update_by_id(
        org_detail.id, schemas.OrganisationDetailsIn.model_validate(filtered_data)
    )

    return schemas.OrganisationDetailsDB.model_validate(record)
