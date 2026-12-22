from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.controllers import (
    create_org,
    get_alternative_values_from_columns,
    get_orgs,
    remove_org,
    update_org,
    update_org_show_page,
)
from app.controllers import flow as flow_controller
from app.crud.organisation import OrganisationRepository
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.middleware.authorisation.schemas import Role
from app.middleware.keycloak_authenticator import get_current_user
from app.middleware.middleware import get_db
from app.schemas.flow import FlowStructure
from app.schemas.misc import SortOrder
from app.schemas.organization import (
    GetOrganisationsResponse,
    OrganisationConfig,
    OrganisationConfigIn,
)
from app.services.keycloak import KeycloakUser
from app.services.rag.indexer import index_organisation, remove_source, schedule

router = APIRouter(tags=["Organisatie"])


@router.get(
    "/organisation",
    response_model=GetOrganisationsResponse,
    dependencies=[Depends(Authoriser(AuthType.BaseOnly))],
)
def get_all_orgs(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=10000)] = 10000,
    skip: Annotated[int, Query(ge=0)] = 0,
    q: Annotated[str | None, Query(max_length=50)] = None,
    sort_by: Annotated[str | None, Query()] = None,
    order: Annotated[SortOrder, Query()] = SortOrder.asc,
):
    return get_orgs(db, user=user, limit=limit, skip=skip, q=q, sort_by=sort_by, order=order)


@router.post(
    "/organisation",
    status_code=status.HTTP_201_CREATED,
    response_model=OrganisationConfig,
    dependencies=[Depends(Authoriser(AuthType.RoleOnly, role=Role.Administrator))],
)
def post_org(
    body: OrganisationConfigIn,
    db: Annotated[Session, Depends(get_db)],
    background_tasks: BackgroundTasks,
) -> OrganisationConfig:
    result = create_org(db, body)
    schedule(background_tasks, index_organisation, body.code)
    return result


@router.put(
    "/organisation/{organisation_id}",
    response_model=OrganisationConfig,
    dependencies=[Depends(Authoriser(AuthType.RoleOnly, role=Role.Administrator))],
)
def put_org(
    body: OrganisationConfigIn,
    db: Annotated[Session, Depends(get_db)],
    as_org: Annotated[str, Path(alias="organisation_id")],
    background_tasks: BackgroundTasks,
) -> OrganisationConfig:
    result = update_org(db, as_org, body)
    schedule(background_tasks, index_organisation, body.code)
    return result


@router.delete(
    "/organisation/{organisation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Depends(Authoriser(AuthType.RoleOnly, role=Role.Administrator))],
)
def delete_org(
    db: Annotated[Session, Depends(get_db)],
    as_org: Annotated[str, Path(alias="organisation_id")],
    background_tasks: BackgroundTasks,
) -> None:
    # as_org is the organisation's org_id, not its code -- remove_source keys
    # on code, so it's looked up before remove_org deletes the row.
    org = OrganisationRepository(db).get_by_org_id(as_org)
    result = remove_org(db, as_org)
    if org is not None:
        remove_source("organisation", org.code)
    return result


@router.put(
    "/organisation/{organisation_id}/show_page/{change_to}",
    response_model=OrganisationConfig,
    dependencies=[Depends(Authoriser(AuthType.OrgRole, role=Role.OrgDetail))],
)
def put_org_show_page(
    db: Annotated[Session, Depends(get_db)],
    as_org: Annotated[str, Path(alias="organisation_id")],
    show_page: Annotated[bool, Path(alias="change_to")],
    background_tasks: BackgroundTasks,
) -> OrganisationConfig:
    result = update_org_show_page(db, as_org, show_page)
    # index_organisation drops the page from the assistant when show_page is off
    # and indexes it again when it is on. Without this the assistant kept citing
    # a hidden page until the nightly reconcile.
    schedule(background_tasks, index_organisation, result.code)
    return result


@router.get(
    "/organisation/{organisation_id}/flow",
    dependencies=[Depends(Authoriser(AuthType.OrgRole, role=Role.Administrator))],
)
def get_one_flow(
    db: Annotated[Session, Depends(get_db)],
    as_org: Annotated[str, Path(alias="organisation_id")],
) -> FlowStructure:
    return flow_controller.get_one(db, as_org)


@router.get(
    "/organisation/{organisation_name}/altnames",
    dependencies=[Depends(Authoriser(AuthType.OrgRole, role=Role.Administrator))],
)
def get_alt_names(
    db: Annotated[Session, Depends(get_db)],
    as_org: Annotated[str, Path(alias="organisation_name")],
) -> list[str]:
    return get_alternative_values_from_columns(db, as_org)


@router.post(
    "/organisation/recalculate-hierarchy-stats",
    dependencies=[Depends(Authoriser(AuthType.RoleOnly, role=Role.Administrator))],
)
def recalculate_hierarchy_stats(
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """
    Manually trigger recalculation of organisation hierarchy statistics.
    This updates has_published_descendants and descendant_algorithm_count
    for all organisations. Use after migration or if data gets out of sync.
    """
    org_repo = OrganisationRepository(db)
    org_repo.recalculate_hierarchy_stats()
    return {"status": "success", "message": "Hierarchy stats recalculated"}
