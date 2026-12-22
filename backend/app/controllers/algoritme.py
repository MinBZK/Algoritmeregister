import functools
import time
from typing import TYPE_CHECKING

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app import schemas
from app.crud import AlgoritmeVersionRepository
from app.crud.organisation import OrganisationRepository
from app.middleware.authorisation.schemas import Role, State
from app.schemas.misc import Language
from app.services.keycloak import KeycloakUser
from app.utils.logger import get_logger

logger = get_logger(__name__)

if TYPE_CHECKING:
    from app.infrastructure.embeddings.bert import Embeddor

_NFI_MODEL = "NetherlandsForensicInstitute/robbert-2022-dutch-sentence-transformers"


@functools.cache
def get_embeddor() -> "Embeddor":
    """Imported here rather than at module scope on purpose.

    `Embeddor` pulls in torch and transformers, which cost 286 MB of RSS at
    import time on every API pod -- and the serving path never uses them. The
    only caller of this function is `embed_version()`, which nothing in the
    API calls; the local model belongs to the nightly ETL job
    (`etl/jobs/calculate_embeddings.py`) and to one alembic migration, both of
    which import `Embeddor` directly. Keeping the import in the function body
    means the API pays for torch only if something actually asks to embed.
    """
    from app.infrastructure.embeddings.bert import Embeddor

    return Embeddor(_NFI_MODEL)


def get_algoritme_owner(db: Session, user: KeycloakUser, lars: str) -> schemas.OrganisationIn:
    organisation_repo = OrganisationRepository(db)
    organisation = organisation_repo.get_by_lars(lars)
    if not organisation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="NOT_FOUND")

    if Role.Administrator in user.roles or Role.AllGroups in user.roles:
        return organisation

    if organisation.org_id not in user.groups:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="NO_ACCESS")

    return organisation


def get_algoritme_versions_by_id(
    db: Session, lars: str, include_archived: bool = False
) -> list[schemas.AlgoritmeVersionLastEdit]:
    algoritme_version_repo = AlgoritmeVersionRepository(db)
    versions = algoritme_version_repo.get_all_versions_by_lars_by_lang(lars, Language.NLD)
    if not include_archived:
        versions = [version for version in versions if version.state != State.ARCHIVED]
    return versions


def get_archived_versions(db: Session, org: str) -> list[schemas.AlgoritmeVersionLastEdit]:
    algoritme_version_repo = AlgoritmeVersionRepository(db)
    all_versions = algoritme_version_repo.get_archive(org, Language.NLD)
    schema_versions = [
        schemas.AlgoritmeVersionLastEdit.model_validate(version) for version in all_versions
    ]
    return schema_versions


def embed_version(
    db: Session,
    lars: str,
) -> None:
    t0 = time.perf_counter()
    algoritme_version_repo = AlgoritmeVersionRepository(db)
    algoritme_version = algoritme_version_repo.get_latest_by_lars_by_lang(lars, Language.NLD)
    if algoritme_version is None:
        raise ValueError(f"No algoritme version found for lars: {lars}")

    if not algoritme_version.name or not algoritme_version.description_short:
        raise ValueError("Algoritme version is missing required fields")

    vector = get_embeddor().embed_query(
        algoritme_version.name + " - " + algoritme_version.description_short
    )
    algoritme_version.embedding_nfi = vector  # ty:ignore[unresolved-attribute]
    db.add(algoritme_version)
    db.commit()
    logger.info("time to embed algoritme %s", time.perf_counter() - t0)
