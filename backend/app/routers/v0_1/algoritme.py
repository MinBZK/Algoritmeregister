from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Path, routing, status
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from app import controllers, schemas
from app.controllers.action import update_state_by_lars
from app.core.api import api_text, responses
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.middleware.authorisation.require_ownership import RequireOwnership
from app.middleware.authorisation.schemas import Permission, Role
from app.middleware.keycloak_authenticator import get_current_user
from app.middleware.middleware import get_db
from app.services.keycloak import KeycloakUser

version = __name__.split(".")[-2]
input_schema = schemas.create_algorithm_in_schema(version)
output_schemas = schemas.get_all_output_schemas_union()
published_output_schema = schemas.create_algorithm_schema(version)

version_str = version[1:].replace("_", ".")
deprecation_notice = """
<h3>⚠️ Belangrijke mededeling</h3>
De API versies 0.1.0,  0.4.0 en 1.0.0 worden voortaan verkort naar respectievelijk 0.1, 0.4 en 1.0.
<br>
Gebruik in de API URLs dus aanleverapi/<b>v0_1</b>, aanleverapi/<b>v0_4</b> en aanleverapi/<b>v1_0</b>.
"""

api = FastAPI(
    docs_url="/api-docs",
    description=deprecation_notice,
    title=f"Algoritmeregister aanlevering API, versie {version_str} ",
    swagger_ui_parameters={
        "displayRequestDuration": True,
        "defaultModelsExpandDepth": -1,
    },
)
limiter = Limiter(key_func=get_remote_address, default_limits=["25/minute"])
api.state.limiter = limiter
api.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # ty:ignore[invalid-argument-type]
api.add_middleware(SlowAPIMiddleware)

router = APIRouter()
published_router = APIRouter()
action_router = APIRouter()


@router.get(
    "/organizations/{organisation_id}/algorithms",
    response_model=list[schemas.AlgorithmSummary],
    responses=responses["get_all"],
    summary=api_text["get_all"]["summary"],
    description=api_text["get_all"]["description"],
    dependencies=[Depends(Authoriser(AuthType.OrgOnly))],
)
def get_all_algorithms(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[str, Path(alias="organisation_id")],
    as_org: Annotated[str, Path(alias="organisation_id")],
) -> list[schemas.AlgorithmSummary]:
    result = controllers.algoritme_version.get_algorithm_summary(
        as_org=as_org,
        db=db,
    )
    return result


@router.get(
    "/organizations/{organisation_id}/algorithms/{algorithm_id}",
    response_model=output_schemas | None,
    responses=responses["get_one"],
    summary=api_text["get_one"]["summary"],
    description=api_text["get_one"]["description"],
    dependencies=[
        Depends(Authoriser(AuthType.OrgPermission, permission=Permission.GET_ALGORITHM_VERSION)),
        Depends(RequireOwnership),
    ],
)
def get_one_algorithm(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[str, Path(alias="organisation_id")],
    lars: Annotated[str, Path(alias="algorithm_id")],
) -> schemas.AlgoritmeVersionDB:
    return controllers.algoritme_version.get_one_newest(lars=lars, db=db)


@router.post(
    "/organizations/{organisation_id}/algorithms",
    status_code=status.HTTP_201_CREATED,
    response_model=schemas.NewAlgorithmResponse,
    responses=responses["post"],
    summary=api_text["post"]["summary"],
    description=api_text["post"]["description"],
    dependencies=[
        Depends(Authoriser(AuthType.OrgPermission, permission=Permission.POST_ALGORITHM_VERSION)),
    ],
)
def create_one_algorithm(
    db: Annotated[Session, Depends(get_db)],
    body: input_schema,
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    _: Annotated[str, Path(alias="organisation_id")],
    as_org: Annotated[str, Path(alias="organisation_id")],
) -> schemas.NewAlgorithmResponse:
    # The standard_version can not be required, because it isn't according to BZK.
    if body.standard_version is None:
        body.standard_version = version_str

    algoritme_version = schemas.AlgoritmeVersionContent(**body.model_dump())
    return controllers.algoritme_version.post_one(
        as_org=as_org, body=algoritme_version, db=db, user=user
    )


@router.put(
    "/organizations/{organisation_id}/algorithms/{algorithm_id}",
    responses=responses["put"],
    summary=api_text["put"]["summary"],
    description=api_text["put"]["description"],
    dependencies=[
        Depends(Authoriser(AuthType.OrgPermission, permission=Permission.PUT_ALGORITHM_VERSION)),
        Depends(RequireOwnership),
    ],
)
def update_one_algorithm(
    db: Annotated[Session, Depends(get_db)],
    body: input_schema,
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    _: Annotated[str, Path(alias="organisation_id")],
    lars: Annotated[str, Path(alias="algorithm_id")],
) -> schemas.AlgorithmActionResponse | None:
    algoritme_version = schemas.AlgoritmeVersionContent(**body.model_dump())
    return controllers.algoritme_version.update_new_version(
        body=algoritme_version, lars=lars, db=db, user=user
    )


@action_router.get(
    "/organizations/{organisation_id}/algorithms/{algorithm_id}/preview",
    response_model=schemas.PreviewUrl,
    responses=responses["preview"],
    summary=api_text["preview"]["summary"],
    description=api_text["preview"]["description"],
    dependencies=[
        Depends(Authoriser(AuthType.OrgPermission, permission=Permission.GET_ALGORITHM_VERSION)),
        Depends(RequireOwnership),
    ],
)
def get_one_preview_url(
    db: Annotated[Session, Depends(get_db)],
    background_tasks: BackgroundTasks,
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    _: Annotated[str, Path(alias="organisation_id")],
    lars: Annotated[str, Path(alias="algorithm_id")],
) -> schemas.PreviewUrl:
    background_tasks.add_task(
        controllers.algoritme_version.wait_then_disable_preview, lars=lars, db=db
    )
    return controllers.algoritme_version.get_preview_link(lars=lars, db=db, user=user)


@published_router.get(
    "/organizations/{organisation_id}/published-algorithms/{algorithm_id}",
    response_model=published_output_schema | None,
    responses=responses["get_one_published"],
    summary=api_text["get_one_published"]["summary"],
    description=api_text["get_one_published"]["description"],
    dependencies=[
        Depends(Authoriser(AuthType.OrgPermission, permission=Permission.GET_ALGORITHM_VERSION)),
        Depends(RequireOwnership),
    ],
)
def get_one_published_algorithm(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[str, Path(alias="organisation_id")],
    lars: Annotated[str, Path(alias="algorithm_id")],
) -> schemas.versions.AlgorithmBase:
    return controllers.algoritme_version.get_one_published(lars=lars, db=db, api_version=version)


@action_router.delete(
    "/organizations/{organisation_id}/published-algorithms/{algorithm_id}/retract",
    responses=responses["delete"],
    summary=api_text["delete"]["summary"],
    description=api_text["delete"]["description"],
    dependencies=[
        Depends(
            Authoriser(AuthType.OrgRightStateChange, legacy_action_key="retract"),
        ),
        Depends(RequireOwnership),
    ],
)
def retract_one_published_algorithm(
    db: Annotated[Session, Depends(get_db)],
    background_tasks: BackgroundTasks,
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    as_org: Annotated[str, Path(alias="organisation_id")],
    lars: Annotated[str, Path(alias="algorithm_id")],
) -> None:
    """
    Legacy endpoint, to be used only by ictu_last flows.
    Equal to moving from PUBLISHED TO STATE_1.
    """
    response = update_state_by_lars(
        db=db,
        user=user,
        lars=lars,
        as_org=as_org,
        action_key="retract",
        background_tasks=background_tasks,
    )
    return response


@action_router.put(
    "/organizations/{organisation_id}/algorithms/{algorithm_id}/release",
    responses=responses["release"],
    summary=api_text["release"]["summary"],
    description=api_text["release"]["description"],
    dependencies=[
        Depends(
            Authoriser(AuthType.OrgRightStateChange, legacy_action_key="release"),
        ),
        Depends(RequireOwnership),
    ],
)
def release_one_algorithm(
    db: Annotated[Session, Depends(get_db)],
    background_tasks: BackgroundTasks,
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    as_org: Annotated[str, Path(alias="organisation_id")],
    lars: Annotated[str, Path(alias="algorithm_id")],
) -> schemas.AlgorithmActionResponse | None:
    """
    Legacy endpoint, to be used only by ictu_last flows.
    Equal to moving from STATE_1 to STATE_2.
    """
    response = update_state_by_lars(
        db=db,
        user=user,
        lars=lars,
        as_org=as_org,
        action_key="release",
        background_tasks=background_tasks,
    )
    return response


@action_router.put(
    "/organizations/{organisation_id}/algorithms/{algorithm_id}/publish",
    responses=responses["publish"],
    summary=api_text["publish"]["summary"],
    description=api_text["publish"]["description"],
    include_in_schema=False,
    dependencies=[
        Depends(Authoriser(AuthType.OrgRightStateChange, legacy_action_key="publish")),
        Depends(RequireOwnership),
    ],
)
def publish_one_algorithm(
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    lars: Annotated[str, Path(alias="algorithm_id")],
    as_org: Annotated[str, Path(alias="organisation_id")],
) -> schemas.AlgorithmActionResponse | None:
    """
    Legacy endpoint, to be used only by ictu_last flows.
    Equal to moving from STATE_2 to PUBLISHED.
    """
    return update_state_by_lars(
        db=db,
        user=user,
        lars=lars,
        action_key="publish",
        as_org=as_org,
        background_tasks=background_tasks,
    )


@action_router.delete(
    "/organizations/{organisation_id}/algorithms/{algorithm_id}/remove",
    responses=responses["remove"],
    summary=api_text["remove"]["summary"],
    description=api_text["remove"]["description"],
    include_in_schema=False,
    dependencies=[
        Depends(Authoriser(AuthType.RoleOnly, role=Role.Administrator)),
        Depends(RequireOwnership),
    ],
)
def remove_one_algorithm(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[str, Path(alias="organisation_id")],
    lars: Annotated[str, Path(alias="algorithm_id")],
) -> schemas.AlgorithmActionResponse | None:
    return controllers.algoritme_version.remove_one(lars=lars, db=db)


@router.put(
    "/organizations/{organisation_id}/algorithms/{algorithm_id}/archive_version",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(Authoriser(AuthType.OrgPermission, permission=Permission.PUT_ALGORITHM_VERSION)),
        Depends(RequireOwnership),
    ],
)
def archive_algorithm_version(
    archive_request: schemas.ArchiveVersionRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    as_org: Annotated[str, Path(alias="organisation_id")],
    lars: Annotated[str, Path(alias="algorithm_id")],
) -> None:
    return controllers.algoritme_version.set_archive_status(
        version_id=archive_request.algorithm_version_id,
        lars=lars,
        db=db,
        archived=True,
        user_id=user.username,
    )


@router.put(
    "/organizations/{organisation_id}/algorithms/{algorithm_id}/unarchive_version",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(Authoriser(AuthType.OrgPermission, permission=Permission.PUT_ALGORITHM_VERSION)),
        Depends(RequireOwnership),
    ],
)
def unarchive_algorithm_version(
    archive_request: schemas.ArchiveVersionRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    as_org: Annotated[str, Path(alias="organisation_id")],
    lars: Annotated[str, Path(alias="algorithm_id")],
) -> None:
    return controllers.algoritme_version.set_archive_status(
        version_id=archive_request.algorithm_version_id,
        lars=lars,
        db=db,
        archived=False,
        user_id=user.username,
    )


api.include_router(router, tags=["Algoritmes in ontwikkeling"])
api.include_router(published_router, tags=["Gepubliceerde algoritmes"])
api.include_router(action_router, tags=["Acties"])

# Rename all the operation_id's  in the schema to the name of the corresponding route.
for route in api.routes:
    if isinstance(route, routing.APIRoute):
        route.operation_id = route.name
