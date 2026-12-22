from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import schemas
from app.controllers.action import (
    get_available_actions_by_lars,
    update_state_by_lars,
)
from app.controllers.algoritme import (
    get_algoritme_owner,
    get_algoritme_versions_by_id,
    get_archived_versions,
)
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.middleware.authorisation.require_ownership import RequireOwnership
from app.middleware.authorisation.schemas import Permission
from app.middleware.keycloak_authenticator import get_current_user
from app.middleware.middleware import get_db
from app.schemas.action import (
    StateChangeActionOut,
)
from app.services.keycloak import KeycloakUser

router = APIRouter(tags=["Algoritme"])


@router.get(
    "/organisations/{organisation_id}/algorithms/archived-versions",
    response_model=list[schemas.AlgoritmeVersionLastEdit],
    dependencies=[
        Depends(Authoriser(AuthType.OrgPermission, permission=Permission.PUT_ALGORITHM_VERSION)),
    ],
)
def get_archived_algorithm_versions(
    organisation_id: str,
    db: Annotated[Session, Depends(get_db)],
):
    return get_archived_versions(db, organisation_id)


@router.get(
    "/algoritme/find/{algoritme_id}",
    response_model=schemas.OrganisationIn,
    dependencies=[Depends(Authoriser(AuthType.BaseOnly))],
)
def find_algoritme_owner(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    lars: Annotated[str, Path(alias="algoritme_id")],
):
    return get_algoritme_owner(db, user, lars)


@router.get(
    "/organisations/{organisation_id}/algorithms/{algorithm_id}/versions",
    response_model=list[schemas.AlgoritmeVersionLastEdit],
    dependencies=[
        Depends(Authoriser(AuthType.OrgPermission, permission=Permission.GET_ALGORITHM_VERSION)),
        Depends(RequireOwnership),
    ],
)
def get_all_versions(
    db: Annotated[Session, Depends(get_db)],
    lars: Annotated[str, Path(alias="algorithm_id")],
    include_archived: bool = False,
):
    return get_algoritme_versions_by_id(db, lars, include_archived)


@router.get(
    "/organisations/{organisation_id}/algorithms/{algorithm_id}/available-actions",
    response_model=list[StateChangeActionOut],
    dependencies=[
        Depends(Authoriser(AuthType.OrgPermission, permission=Permission.GET_ALGORITHM_VERSION)),
        Depends(RequireOwnership),
    ],
)
def get_available_actions(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    lars: Annotated[str, Path(alias="algorithm_id")],
    _: Annotated[str, Path(alias="organisation_id")],
):
    # A client may still send ?algorithm_version_id=; it is deliberately ignored,
    # the version is resolved from the path LARS.
    return get_available_actions_by_lars(db, user, lars)


@router.put(
    "/organisations/{organisation_id}/algorithms/{algorithm_id}/state/{action_name}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[
        Depends(Authoriser(AuthType.OrgRightStateChange)),
        Depends(RequireOwnership),
    ],
)
def update_state(
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    lars: Annotated[str, Path(alias="algorithm_id")],
    as_org: Annotated[str, Path(alias="organisation_id")],
    action_name: Annotated[str, Path(alias="action_name")],
    reviewed_version_id: Annotated[int | None, Query(alias="algorithm_version_id")] = None,
):
    # The version the client reviewed does NOT decide the role -- that
    # stays keyed on the path LARS. It is passed on only so the
    # controller can refuse (409) when a newer version was released during review.
    return update_state_by_lars(
        db=db,
        user=user,
        lars=lars,
        as_org=as_org,
        action_key=action_name,
        background_tasks=background_tasks,
        reviewed_version_id=reviewed_version_id,
    )


@router.get("/algoritme/total-count", dependencies=[Depends(Authoriser(AuthType.BaseOnly))])
def get_total_count(db: Annotated[Session, Depends(get_db)]) -> int:
    stmt = "SELECT count(id) FROM algoritme_version WHERE state = 'PUBLISHED' AND language='NLD'"
    return db.execute(text(stmt)).scalar_one()
