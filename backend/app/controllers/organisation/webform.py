from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app import models, schemas
from app.crud.organisation import OrganisationRepository
from app.crud.organisation_details import OrganisationDetailsRepository
from app.crud.self_service_logging import SelfServiceLoggingRepository
from app.middleware import kc_settings
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.schemas import Role
from app.models.organisation import Organisation
from app.schemas.misc import Language, SortOrder
from app.schemas.organization import (
    GetOrganisationsResponse,
    OrganisationConfig,
    OrganisationConfigIn,
)
from app.services.keycloak import KeycloakUser
from app.services.keycloak.repository import KeycloakRepository
from app.services.keycloak.schemas import KeycloakUserUpdate


def get_orgs(
    db: Session,
    user: KeycloakUser,
    limit: int | None = None,
    skip: int | None = None,
    q: str | None = None,
    sort_by: str | None = None,
    order: SortOrder = SortOrder.asc,
) -> GetOrganisationsResponse:
    # Two indexed queries (page + count) beat fetching the whole table and
    # paginating in Python — the COUNT(*) is microseconds on Postgres while
    # the prior approach validated every row through Pydantic.
    org_details_repo = OrganisationDetailsRepository(db)
    if Role.AllGroups in user.roles or Role.Administrator in user.roles:
        orgs = org_details_repo.get_org_configs_by_lang(
            Language.NLD, limit=limit, skip=skip, q=q, sort_by=sort_by, order=order
        )
        count = org_details_repo.count_org_configs_by_lang(Language.NLD, q=q)
    else:
        orgs = org_details_repo.get_org_configs_by_org_id_list_by_lang(
            user.groups, Language.NLD, limit=limit, skip=skip, q=q, sort_by=sort_by, order=order
        )
        count = org_details_repo.count_org_configs_by_org_id_list_by_lang(
            user.groups, Language.NLD, q=q
        )
    return GetOrganisationsResponse(organisations=orgs, count=count)


def is_unique_code(db: Session, organisation: OrganisationConfigIn) -> bool:
    """Test for presence of the organisation code in the DB. If found, throws an HTTPException"""
    organisation_repo = OrganisationRepository(db)
    duplicate_code = organisation_repo.get_by_code(organisation.code)
    if duplicate_code is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="CODE_TAKEN")
    return True


def is_unique_org_id(db: Session, organisation: OrganisationConfigIn) -> bool:
    """Test for presence of the organisation code in the DB. If found, throws an HTTPException"""
    organisation_repo = OrganisationRepository(db)
    duplicate_org_id = organisation_repo.get_by_org_id(organisation.org_id)
    if duplicate_org_id is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="ORG_ID_TAKEN")
    return True


def is_unique_name(db: Session, config: OrganisationConfigIn) -> bool:
    """Test for presence of the organisation name in the DB. If found, throws an HTTPExcetion"""
    org_detail_repo = OrganisationDetailsRepository(db)
    duplicate_name = org_detail_repo.get_by_name(config.name)
    if duplicate_name is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="NAME_TAKEN")
    return True


def create_org(db: Session, config: OrganisationConfigIn) -> OrganisationConfig:
    is_unique_name(db, config)
    is_unique_code(db, config)
    is_unique_org_id(db, config)

    org_model = models.Organisation(
        roo_type=config.roo_type,
        code=config.code,
        flow=config.flow,
        org_id=config.org_id,
    )
    db.add(org_model)
    db.flush()

    org_detail_model = models.OrganisationDetails(
        name=config.name, language=Language.NLD, organisation_id=org_model.id
    )
    db.add(org_detail_model)
    db.commit()

    org_detail_repo = OrganisationDetailsRepository(db)
    org_config = org_detail_repo.get_org_configs_by_org_id_by_lang(config.org_id, Language.NLD)
    if not org_config:
        raise HTTPException(status.HTTP_409_CONFLICT, "RECORD_NOT_FOUND")

    return org_config


def update_org(
    db: Session,
    org_id: str,
    config: OrganisationConfigIn,
) -> OrganisationConfig:
    current_org_query = (
        db.query(
            models.Organisation.id,
            models.Organisation.code,
            models.Organisation.org_id,
            models.Organisation.roo_type,
            models.OrganisationDetails.name,
        )
        .join(
            models.Organisation,
            models.Organisation.id == models.OrganisationDetails.organisation_id,
        )
        .filter(
            models.OrganisationDetails.language == Language.NLD,
            models.Organisation.org_id == org_id,
        )
    )
    current_org = current_org_query.first()
    if not current_org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ORG_NOT_FOUND")

    if current_org.name != config.name:
        # On name change, test for uniqueness.
        is_unique_name(db, config)

    if org_id != config.org_id:
        # On name change, test for uniqueness.
        is_unique_org_id(db, config)

    db.query(models.Organisation).filter(models.Organisation.org_id == org_id).update(
        {
            models.Organisation.org_id: config.org_id,
            models.Organisation.roo_type: config.roo_type,
            models.Organisation.flow: config.flow,
        },
        synchronize_session=False,
    )
    db.query(models.OrganisationDetails).filter(
        models.OrganisationDetails.organisation_id == current_org.id,
        models.OrganisationDetails.language == Language.NLD,
    ).update({models.OrganisationDetails.name: config.name}, synchronize_session=False)
    # If update is succesful, and code changed, also update the rights of the users.
    if org_id != config.org_id:
        kc_repo = KeycloakRepository(kc_settings)
        users = kc_repo.get_all(group=org_id)
        for user in users:
            new_groups = [config.org_id] + [g for g in user.groups if g != org_id]
            updated_user = {**user.model_dump(), "groups": new_groups}
            kc_repo.update_user(user.id, KeycloakUserUpdate.model_validate(updated_user))

    db.commit()

    org_details_repo = OrganisationDetailsRepository(db)
    org_config = org_details_repo.get_org_configs_by_org_id_by_lang(config.org_id, Language.NLD)
    if not org_config:
        raise HTTPException(status.HTTP_409_CONFLICT, "RECORD_NOT_FOUND")
    if org_config.flow == Flow.SELF_PUBLISH_TWO:
        self_service_logging_repo = SelfServiceLoggingRepository(db)
        self_service_logging_repo.add_latest_algo_version_entry_by_org(org_id)
    return org_config


def remove_org(
    db: Session,
    org_id: str,
) -> None:
    org_repo = OrganisationRepository(db)
    org = org_repo.get_by_org_id(org_id)
    if not org:
        raise HTTPException(404)
    org_repo.delete_by_org_id(org_id)


def update_org_show_page(db: Session, org_id: str, show_page: bool) -> OrganisationConfig:
    org_repo = OrganisationRepository(db)
    org = org_repo.get_by_org_id(org_id)
    if not org:
        raise HTTPException(status.HTTP_404_NOT_FOUND)

    org.show_page = show_page
    item = schemas.OrganisationIn.model_validate(org)
    org_repo.update_by_org_id(org.org_id, item)

    org_detail_repo = OrganisationDetailsRepository(db)
    org_config = org_detail_repo.get_org_configs_by_org_id_by_lang(org_id, Language.NLD)
    if not org_config:
        raise HTTPException(status.HTTP_409_CONFLICT, "RECORD_NOT_FOUND")
    return org_config


def get_alternative_values_from_columns(db: Session, org_code: str) -> list[str]:
    """
    Fetch unique non-null values from specified Organisation name-related columns.
    Only fetches values from the organization with the specified code.

    Args:
        db: Database session
        org_code: Organization code to identify the org

    Returns:
        List of unique values from the specified columns
    """
    all_values = []

    # Define name-related attributes directly from the model
    name_related_attrs = [
        Organisation.official_name,
        Organisation.alternative_name,
        Organisation.abbreviation,
        Organisation.label,
        Organisation.official_name_with_type,
        Organisation.official_name_without_type,
        Organisation.official_name_for_sorting,
        Organisation.preferred_name_without_type,
        Organisation.preferred_name_including_type,
        Organisation.preferred_name_for_sorting,
        Organisation.tooi_alternative_name,
    ]

    # Get column names from attributes
    columns = [attr.key for attr in name_related_attrs]

    org_repo = OrganisationRepository(db)
    org = org_repo.get_by_code(org_code)

    # Get the values from the org object for the selected columns
    for column_name in columns:
        value = getattr(org, column_name)
        if value and value not in all_values:
            all_values.append(value)

    return all_values
