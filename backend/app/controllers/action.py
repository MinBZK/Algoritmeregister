from fastapi import BackgroundTasks, HTTPException
from fastapi_cache import FastAPICache
from sqlalchemy.orm import Session

from app.controllers.algoritme_version.endpoints import (
    set_highlighted_algorithms,
)
from app.controllers.mailing import send_email
from app.controllers.user import get_from_keycloak_user
from app.core.settings import Settings
from app.crud.action_history import ActionHistoryRepository
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.crud.organisation import OrganisationRepository
from app.crud.self_service_logging import SelfServiceLoggingRepository
from app.middleware.authorisation.config._base import (
    load_flow_configurations,
)
from app.middleware.authorisation.schemas import State
from app.middleware.authorisation.user_configuration import UserConfiguration
from app.schemas.action import StateChangeAction
from app.schemas.action_history import ActionHistoryIn
from app.schemas.misc import Language, OperationEnum
from app.services.keycloak.schemas import KeycloakUser
from app.services.rag.indexer import index_publication, schedule
from app.utils.logger import get_logger

logger = get_logger(__name__)
env_settings = Settings()


def _after_state_change(background_tasks: BackgroundTasks, lars: str) -> None:
    # index_publication removes the rows itself when no published NLD version
    # is left, so one hook covers publish, retract and expire alike.
    schedule(background_tasks, index_publication, lars)


async def _clear_dashboard_cache() -> None:
    """Invalidate the cached dashboard responses so published/retracted counts
    show up immediately. No-op when the cache backend has not been initialised
    (e.g. unit tests that don't run the app lifespan)."""
    if FastAPICache._init:
        await FastAPICache.clear(namespace="dashboard")


def get_state_change_action(db: Session, as_org: str, action_key: str) -> StateChangeAction:
    """
    Provides an action based on the organisation (e.g. their flow)
    and the requested action_key.
    """
    all_flows = load_flow_configurations()

    org_repository = OrganisationRepository(db)
    org = org_repository.get_by_org_id(as_org)
    if not org:
        raise HTTPException(404)
    flow = all_flows[org.flow]
    return flow["state_change_actions"][action_key]


def get_available_actions_by_lars(
    db: Session,
    keycloak_user: KeycloakUser,
    lars: str,
) -> list[StateChangeAction]:
    """
    Provides the actions available based on the user and
    the state of the requested algorithm description, and
    the flow in which the organisation operates.
    """
    # Collect algorithm description to get the state and flow.
    algo_repository = AlgoritmeVersionRepository(db)
    algo = algo_repository.get_latest_by_lars_by_lang(lars, Language.NLD)
    if not algo:
        raise HTTPException(404)
    organisation = algo.owner

    user = get_from_keycloak_user(db, keycloak_user)
    user_config = UserConfiguration(user, db)
    # Roles in SELF_PUBLISH_TWO are decided per version: always the one shown here,
    # never a client-supplied id.
    all_permissions = user_config._state_change_permissions(organisation, algo.id)
    for a in all_permissions:
        if a.origin_state != algo.state:
            a.enabled = False
    return all_permissions


_ACTION_KEY_TO_OPERATION = {
    "publish": OperationEnum.published,
    "release": OperationEnum.released,
    "retract": OperationEnum.retracted,
    "release_to_2": OperationEnum.released,
    "reject_to_1": OperationEnum.rejected,
}


def _expire_other_language_versions(
    algo_repository: AlgoritmeVersionRepository,
    action_history_repo: ActionHistoryRepository,
    lars: str,
    user: KeycloakUser,
) -> None:
    """Retraction or publication: expire every language's version and log a
    retracted action for each. The NLD record gets its own explicit state change
    and history entry separately, right after this.
    """
    algos_all_lang = algo_repository.get_published_by_lars(lars)
    for algo in algos_all_lang:
        algo_repository.update_state_by_id(algo.id, State.EXPIRED)
        action_history_repo.add(
            ActionHistoryIn(
                algoritme_version_id=algo.id,
                user_id=user.username,
                operation=OperationEnum.retracted,
            )
        )


def _trigger_publish_retract_side_effects(
    org_repository: OrganisationRepository, background_tasks: BackgroundTasks, db: Session
) -> None:
    # Recalculate organisation hierarchy stats synchronously (has_published_descendants, etc.)
    # This ensures counts are updated before the user sees the response.
    # Note: recalculate_hierarchy_stats() does its own commit at the end.
    org_repository.recalculate_hierarchy_stats()
    # Retracting or publishing -> set highlighted algorithms
    background_tasks.add_task(set_highlighted_algorithms, db)
    # Publishing/retracting changes the dashboard figures, so invalidate the
    # cached responses immediately instead of waiting for their TTL. Runs as a
    # background task because this function is sync while the clear is async.
    # Note: InMemoryBackend is per-process, so this clears the cache of the
    # pod handling the request; other pods refresh within their TTL.
    background_tasks.add_task(_clear_dashboard_cache)


def update_state_by_lars(
    db: Session,
    user: KeycloakUser,
    lars: str,
    as_org: str,
    action_key: str,
    background_tasks: BackgroundTasks,
    reviewed_version_id: int | None = None,
) -> None:
    """
    Updates the state of the algorithm version, if the origin state matches the current state.
    The variants in other languages are also handled, if it concerns publishing/retraction.
    """
    algo_repository = AlgoritmeVersionRepository(db)
    org_repository = OrganisationRepository(db)
    action_history_repo = ActionHistoryRepository(db)
    self_service_logging_repo = SelfServiceLoggingRepository(db)

    action = get_state_change_action(db, as_org, action_key)
    origin_state = action.origin_state
    target_state = action.target_state
    is_publish_or_retract = origin_state == State.PUBLISHED or target_state == State.PUBLISHED

    latest_nld = algo_repository.get_latest_by_lars_by_lang(lars, Language.NLD)
    if not latest_nld:
        raise HTTPException(404)
    # Bind the action to the version the approver reviewed. If a newer
    # version was released during review, the id the client sends no longer
    # matches the latest, and acting would publish or retract text nobody
    # reviewed under the approver's name. Refuse with 409 instead of acting on
    # whatever happens to be latest now. The role decision stays keyed on the
    # LARS; this only gates the state change.
    if reviewed_version_id is not None and reviewed_version_id != latest_nld.id:
        raise HTTPException(409, "VERSION_CHANGED")
    # The current state must equal the action's origin state for every
    # action, retract (origin PUBLISHED) included. The old exemption for origin
    # PUBLISHED let a retract run from any state -- e.g. rewriting a released
    # (STATE_2) version back to STATE_1 and silently cancelling a pending review.
    if latest_nld.state != origin_state:
        raise HTTPException(400, f"INVALID ORIGIN_STATE, CURRENT STATE: {latest_nld.state}")

    if is_publish_or_retract:
        _expire_other_language_versions(algo_repository, action_history_repo, lars, user)

    # On publication, clean up the self service logging table for this algorithm.
    # Keyed on the version this request changes, not a client-supplied id.
    if target_state == State.PUBLISHED:
        self_service_logging_repo.clean_up_by_algorithm_version_id(latest_nld.id)

    # Update state of NLD record (can be because of published, retracted or anything else.)
    algo_repository.update_state_by_id(latest_nld.id, target_state)
    operation = _ACTION_KEY_TO_OPERATION.get(action.key)
    if operation is None:
        logger.error("This action is not implemented")
        raise HTTPException(500)

    action_history_repo.add(
        ActionHistoryIn(
            algoritme_version_id=latest_nld.id,
            operation=operation,
            user_id=user.username,
        )
    )

    if action.send_email_type is not None:
        background_tasks.add_task(send_email, db=db, email_type=action.send_email_type, lars=lars)
    if is_publish_or_retract:
        _trigger_publish_retract_side_effects(org_repository, background_tasks, db)

    db.commit()
    _after_state_change(background_tasks, lars)
