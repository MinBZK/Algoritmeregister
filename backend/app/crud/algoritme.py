from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app import models, schemas

from .index import IRepository


class AlgoritmeRepository(IRepository[schemas.AlgoritmeIn, schemas.AlgoritmeDB]):
    def __init__(self, session: Session):
        self.session = session

    def __del__(self):
        self.session.commit()

    def get_all(self) -> list[schemas.AlgoritmeDB]:
        stmt = select(models.Algoritme).options(selectinload(models.Algoritme.organisation))
        algoritmes = self.session.scalars(stmt).all()
        return [schemas.AlgoritmeDB.model_validate(a) for a in algoritmes]

    def get_by_lars(self, lars: str) -> schemas.AlgoritmeDB | None:
        stmt = (
            select(models.Algoritme)
            .where(models.Algoritme.lars == lars)
            .options(selectinload(models.Algoritme.organisation))
        )
        algoritme = self.session.scalars(stmt).first()
        if not algoritme:
            return None
        return schemas.AlgoritmeDB.model_validate(algoritme)

    def add(self, item: schemas.AlgoritmeIn) -> schemas.AlgoritmeDB:
        algoritme = models.Algoritme(**item.model_dump())
        self.session.add(algoritme)
        self.session.flush()
        self.session.refresh(algoritme, attribute_names=["organisation"])

        return schemas.AlgoritmeDB.model_validate(algoritme)

    def get_all_lars(self) -> list[str]:
        return list(self.session.execute(select(models.Algoritme.lars)).scalars().all())

    def delete_by_lars(self, lars: str) -> int:
        stmt = delete(models.Algoritme).where(models.Algoritme.lars == lars)
        n_removed = self.session.execute(stmt).rowcount  # ty:ignore[unresolved-attribute]
        self.session.commit()
        return n_removed
