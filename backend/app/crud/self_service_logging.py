from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import models, schemas
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.middleware.authorisation.schemas import State
from app.schemas import Language, OperationEnum

from .index import IRepository


class SelfServiceLoggingRepository(
    IRepository[schemas.SelfServiceLoggingIn, schemas.SelfServiceLoggingDB]
):
    def __init__(self, session: Session):
        self.session = session

    def __del__(self):
        self.session.commit()

    def add(self, item: schemas.SelfServiceLoggingIn) -> schemas.SelfServiceLoggingDB:
        self_service_logging = models.SelfServiceLogging(**item.model_dump())
        self.session.add(self_service_logging)
        self.session.commit()
        return schemas.SelfServiceLoggingDB.model_validate(self_service_logging)

    def get_all(self) -> list[schemas.SelfServiceLoggingDB]:
        stmt = select(models.SelfServiceLogging)
        loggings = self.session.execute(stmt).scalars().all()
        return [schemas.SelfServiceLoggingDB.model_validate(a) for a in loggings]

    def get_by_user_id(self, user_id: str) -> schemas.SelfServiceLoggingDB | None:
        stmt = select(models.SelfServiceLogging).where(models.SelfServiceLogging.user_id == user_id)
        logging = self.session.execute(stmt).scalar_one_or_none()
        return schemas.SelfServiceLoggingDB.model_validate(logging) if logging else None

    def get_by_algorithm_version_id(
        self, algorithm_version_id: str
    ) -> schemas.SelfServiceLoggingDB | None:
        stmt = select(models.SelfServiceLogging).where(
            models.SelfServiceLogging.algoritme_version_id == algorithm_version_id
        )
        logging = self.session.execute(stmt).scalar_one_or_none()
        return schemas.SelfServiceLoggingDB.model_validate(logging) if logging else None

    def get_by_algorithm_version_id_and_user(
        self, algorithm_version_id: int, user_id: str
    ) -> schemas.SelfServiceLoggingDB | None:
        stmt = select(models.SelfServiceLogging).where(
            models.SelfServiceLogging.algoritme_version_id == algorithm_version_id,
            models.SelfServiceLogging.user_id == user_id,
        )
        logging = self.session.execute(stmt).scalar_one_or_none()
        return schemas.SelfServiceLoggingDB.model_validate(logging) if logging else None

    def clean_up_by_algorithm_version_id(self, algorithm_version_id: int) -> None:
        # Get the lars code based on the algoritme version id
        lars_subquery = (
            select(models.Algoritme.lars)
            .join(models.AlgoritmeVersion)
            .where(models.AlgoritmeVersion.id == algorithm_version_id)
            .scalar_subquery()
        )

        # Get all algoritme version ids based on the lars code
        version_ids = (
            select(models.AlgoritmeVersion.id)
            .join(models.Algoritme)
            .where(models.Algoritme.lars == lars_subquery)
            .subquery()
        )

        # Delete all self service logging entries for these version ids
        stmt = delete(models.SelfServiceLogging).where(
            models.SelfServiceLogging.algoritme_version_id.in_(select(version_ids.c.id))
        )

        self.session.execute(stmt)
        self.session.commit()

    def add_latest_algo_version_entry_by_org(self, org_id: str) -> None:
        """Log entry in selfservicelogging for latest concept of algorithm version of the given org.
        Only add entry if not already present."""
        algversion_repo = AlgoritmeVersionRepository(self.session)
        # Retrieve latest algorithmversion in Dutch for the given org
        latest_versions = algversion_repo.get_latest_by_org_by_lang(org_id, Language.NLD)
        # Keep only in conceptstatus
        concept_versions = [
            version for version in latest_versions if version.state == State.STATE_1
        ]

        if not concept_versions:
            return
        # Check which of these versions are already logged
        stmt_existing_versions = select(models.SelfServiceLogging.algoritme_version_id).where(
            models.SelfServiceLogging.algoritme_version_id.in_([v.id for v in concept_versions])
        )
        existing_version_ids = set(self.session.scalars(stmt_existing_versions).all())

        for version in concept_versions:
            if version.id in existing_version_ids:
                continue
            # Search in action history who created or updated this version
            stmt_action = (
                select(models.ActionHistory)
                .where(
                    models.ActionHistory.algoritme_version_id == version.id,
                    models.ActionHistory.operation.in_(
                        [OperationEnum.created, OperationEnum.new_version]
                    ),
                )
                .order_by(models.ActionHistory.create_dt.desc())
                .limit(1)
            )
            action_row = self.session.scalar(stmt_action)
            user_id = action_row.user_id if action_row else "unknown"
            # Log version in self service logging with user from actionhistory
            new_logging = models.SelfServiceLogging(
                user_id=user_id,
                algoritme_version_id=version.id,
            )
            self.session.add(new_logging)
        self.session.commit()
