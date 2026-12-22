from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import models, schemas
from app.controllers.precomputed_values import calc_highlighted_algorithms
from app.core.settings import Settings
from app.crud import (
    ActionHistoryRepository,
    AlgoritmeRepository,
    AlgoritmeVersionRepository,
    OrganisationRepository,
    PreComputedValuesRepository,
    SelfServiceLoggingRepository,
)
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.schemas import State
from app.schemas import Language, OperationEnum, PreComputedValues
from app.services.keycloak import KeycloakUser
from app.services.rag.indexer import remove_source
from app.utils import upc
from app.utils.logger import get_logger

from .util import (
    find_version_changes,
)

logger = get_logger(__name__)
# Version agnostic database handling
env_settings = Settings()


def get_algorithm_summary(
    as_org: str,
    db: Session,
) -> list[schemas.AlgorithmSummary]:
    # Gets latest versions.
    algoritme_version_repository = AlgoritmeVersionRepository(db)
    latest_versions = algoritme_version_repository.get_latest_by_org_by_lang(as_org, Language.NLD)
    published_versions = algoritme_version_repository.get_published_by_org_by_lang(
        as_org, Language.NLD
    )
    # This dict described which algoritme_version row is published for each algorithm.
    # structure:
    #   lars_code : id_in_db
    # published_ids = {
    #   '12345678': '234',
    #   '11111111': '111',
    # }
    published_ids = {}
    if published_versions:
        for published_algo in published_versions:
            lars_code = published_algo.lars
            published_ids[lars_code] = published_algo.id

    # build an 'id' list
    ids = []
    for algo in latest_versions:
        ids.append(algo.id)

    # This is a list of all history associated with the algoritme_version entries.
    stmt = (
        select(models.ActionHistory)
        .where(
            models.ActionHistory.algoritme_version_id.in_(ids),
            or_(
                models.ActionHistory.operation == OperationEnum.created,
                models.ActionHistory.operation == OperationEnum.new_version,
                models.ActionHistory.operation == OperationEnum.released,
                models.ActionHistory.operation == OperationEnum.retracted,
            ),
        )
        .order_by(models.ActionHistory.create_dt.desc())
    )
    algos_history = db.execute(stmt).scalars().all()

    # This dict describes who edited the algoritme_version last.
    # structure:
    #   algoritme_version_id : user_id
    # published_ids = {
    #   '12345678': 'example@example.org',
    #   '11111111': 'example2@example.org',
    # }
    last_edited = {}
    for history_point in algos_history:
        algoritme_version_id = history_point.algoritme_version_id
        if algoritme_version_id not in last_edited:
            last_edited[algoritme_version_id] = history_point.user_id

    summary_list = []
    for latest_algo in latest_versions:
        lars_code = latest_algo.lars

        summary_list.append(
            schemas.AlgorithmSummary(
                name=latest_algo.name,
                schema_version=latest_algo.standard_version,
                last_update_dt=latest_algo.create_dt,
                lars=latest_algo.lars,
                source_id=latest_algo.source_id,
                published=lars_code in published_ids,
                current_version_released=latest_algo.state == State.STATE_2,
                current_version_published=latest_algo.state == State.PUBLISHED,
                last_update_by=last_edited.get(latest_algo.id) or "Onbekend",
                alg_version_id=latest_algo.id,
            )
        )
    summary_list.sort(key=lambda x: x.last_update_dt, reverse=True)
    return summary_list


def get_one_newest(
    lars: str,
    db: Session,
) -> schemas.AlgoritmeVersionDB:
    algoritme_version_repository = AlgoritmeVersionRepository(db)
    newest_algo = algoritme_version_repository.get_latest_by_lars_by_lang(lars, Language.NLD)
    if not newest_algo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Er is geen algoritme met LARS-code: {lars}.",
        )
    return newest_algo


def get_one_published(
    lars: str,
    db: Session,
    api_version: str,
) -> schemas.versions.AlgorithmBase:
    algoritme_version_repository = AlgoritmeVersionRepository(db)
    newest_algo = algoritme_version_repository.get_published_by_lars_by_lang(lars, Language.NLD)
    if not newest_algo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Er is geen gepubliceerd algoritme met LARS-code: {lars}.",
        )
    return schemas.versions.algoritme_version_db_to_algorithm_output(newest_algo, api_version)


def post_one(
    as_org: str,
    body: schemas.AlgoritmeVersionContent,
    db: Session,
    user: KeycloakUser,
) -> schemas.NewAlgorithmResponse:
    organisation_repo = OrganisationRepository(session=db)
    algoritme_version_repo = AlgoritmeVersionRepository(session=db)
    algoritme_repo = AlgoritmeRepository(session=db)
    action_history_repo = ActionHistoryRepository(session=db)

    org = organisation_repo.get_by_org_id(as_org)
    if not org:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="ORG_NOT_FOUND")

    # Generates a unique id for this algorithm.
    current_lars_codes = algoritme_repo.get_all_lars()
    new_lars = upc.find_new_upc(avoid_upc_list=current_lars_codes)

    algoritme = schemas.AlgoritmeIn(lars=new_lars, organisation_id=org.id)
    algoritme_db = algoritme_repo.add(algoritme)

    # Creates new entry in algoritme_version table.
    algoritme_version = schemas.AlgoritmeVersionIn(
        **body.model_dump(),
        algoritme_id=algoritme_db.id,
        language=Language.NLD,
        state=State.STATE_1,
    )
    algoritme_version_db = algoritme_version_repo.add(algoritme_version)

    # Logs action
    action = schemas.ActionHistoryIn(
        algoritme_version_id=algoritme_version_db.id,
        operation=OperationEnum.created,
        user_id=user.username,
    )
    action_history_repo.add(action)

    # Check user flow from organisation table
    if org.flow is Flow.SELF_PUBLISH_TWO:
        # if self-publish two flow then log to self_service table
        self_service_logging_repo = SelfServiceLoggingRepository(db)
        self_service_logging = schemas.SelfServiceLoggingIn(
            algoritme_version_id=algoritme_version_db.id,
            user_id=user.username,
        )
        self_service_logging_repo.add(self_service_logging)

    return schemas.NewAlgorithmResponse(lars_code=new_lars, alg_version_id=algoritme_version_db.id)


def update_new_version(
    body: schemas.AlgoritmeVersionContent,
    lars: str,
    db: Session,
    user: KeycloakUser,
) -> schemas.AlgorithmActionResponse | None:
    algoritme_repo = AlgoritmeRepository(db)
    algoritme_version_repo = AlgoritmeVersionRepository(db)
    action_history_repo = ActionHistoryRepository(db)

    algoritme = algoritme_repo.get_by_lars(lars)
    if not algoritme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ALGORITHM_NOT_FOUND")

    latest_version = algoritme_version_repo.get_latest_by_lars_by_lang(lars, Language.NLD)
    if not latest_version:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ALGORITHM_NOT_FOUND")
    change_found = find_version_changes(
        schemas.AlgoritmeVersionContent(**latest_version.model_dump()), body
    )
    if not change_found:
        return schemas.AlgorithmActionResponse(message="NO_CHANGES")

    # Expire the previous version
    if latest_version.state != State.PUBLISHED:
        algoritme_version_repo.update_state_by_id(latest_version.id, State.EXPIRED)
        action_history_repo.add(
            schemas.ActionHistoryIn(
                algoritme_version_id=latest_version.id,
                operation=OperationEnum.expired,
                user_id=user.username,
            )
        )

    # Build new version
    new_version = schemas.AlgoritmeVersionIn(
        **body.model_dump(),
        algoritme_id=algoritme.id,
        language=Language.NLD,
        state=State.STATE_1,
    )
    new_version = algoritme_version_repo.add(new_version)
    action_history_repo.add(
        schemas.ActionHistoryIn(
            algoritme_version_id=new_version.id,
            operation=OperationEnum.new_version,
            user_id=user.username,
        )
    )
    # Add self service logging if applicable
    organisation_repo = OrganisationRepository(session=db)
    org = organisation_repo.get_by_org_id(new_version.org_id)
    if not org:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="ORG_NOT_FOUND")
    # Check user flow from organisation table
    if org.flow is Flow.SELF_PUBLISH_TWO:
        # if self-publish two flow then log to self_service table
        self_service_logging_repo = SelfServiceLoggingRepository(db)
        self_service_logging = schemas.SelfServiceLoggingIn(
            algoritme_version_id=new_version.id,
            user_id=user.username,
        )
        self_service_logging_repo.add(self_service_logging)
    return schemas.AlgorithmActionResponse(
        message="UPDATED_VERSION_CREATED", lars_code=lars, alg_version_id=new_version.id
    )


def get_preview_link(lars: str, db: Session, user: KeycloakUser) -> schemas.PreviewUrl:
    algoritme_version_repo = AlgoritmeVersionRepository(db)
    action_history_repo = ActionHistoryRepository(db)
    previewed_algo = algoritme_version_repo.preview_latest_by_lars(lars)

    if previewed_algo:
        action_history_repo.add(
            schemas.ActionHistoryIn(
                algoritme_version_id=previewed_algo.id,
                operation=OperationEnum.preview_activated,
                user_id=user.username,
            )
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Er is geen algoritme gevonden met LARS-code: ({lars})",
        )
    url = f"{env_settings.preview_url}/nl/algoritme/C{lars}"
    return schemas.PreviewUrl(url=url)


def remove_one(lars: str, db: Session) -> None:
    algoritme_repository = AlgoritmeRepository(db)
    n_removed = algoritme_repository.delete_by_lars(lars)
    if n_removed == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Er is geen algoritme gevonden met LARS-code: ({lars})",
        )
    db.commit()
    remove_source("publication", lars)


def set_archive_status(
    version_id: int,
    lars: str,
    db: Session,
    archived: bool,
    user_id: str,
) -> None:
    algo_version_repo = AlgoritmeVersionRepository(db)
    algo_version = algo_version_repo.get_by_id(version_id)
    if not algo_version or algo_version.lars != lars:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Er is geen algoritmeversie gevonden met ID: ({version_id})",
        )
    # Archiving is for old, unpublished versions only. Archiving (or
    # "unarchiving") a PUBLISHED version would take it off the register without
    # the retract action and its four-eyes check.
    allowed = algo_version.state not in (State.PUBLISHED, State.ARCHIVED)
    if not archived:
        allowed = algo_version.state == State.ARCHIVED
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"INVALID_STATE_FOR_{'ARCHIVE' if archived else 'UNARCHIVE'}: "
            f"{algo_version.state}",
        )
    new_state = State.ARCHIVED if archived else State.STATE_1
    algo_version_repo.update_state_by_id(version_id, new_state)

    action_history_repo = ActionHistoryRepository(db)
    action_history_repo.add(
        schemas.ActionHistoryIn(
            algoritme_version_id=algo_version.id,
            operation=OperationEnum.archived if archived else OperationEnum.unarchived,
            user_id=user_id,
        )
    )


def set_highlighted_algorithms(db: Session, key=PreComputedValues.highlighted_algorithms) -> None:
    """Refresh the cached `highlighted_algorithms` precomputed values.
    Runs as a FastAPI background task after publish/depublish — failures
    here must not surface as raw ASGI tracebacks, since the user already
    received their 200. Stale cache is recoverable on the next publish."""
    try:
        pre_comp_value_repo = PreComputedValuesRepository(db)
        for lang in Language:
            highlighted_algs = calc_highlighted_algorithms(db, lang)
            data_to_store = {"language": lang, "key": key, "value": highlighted_algs}
            precomputed_value = schemas.PrecomputedValueIn(**data_to_store)
            pre_comp_value_repo.add(precomputed_value)
    except Exception:
        logger.exception("Failed to refresh highlighted_algorithms precomputed cache")
