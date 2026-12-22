from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models, schemas

from .index import IRepository


class ActionHistoryRepository(IRepository[schemas.ActionHistoryIn, schemas.ActionHistoryDB]):
    def __init__(self, session: Session):
        self.session = session

    def __del__(self):
        self.session.commit()

    def get_all(self) -> list[schemas.ActionHistoryDB]:
        actions = self.session.scalars(select(models.ActionHistory)).all()
        return [schemas.ActionHistoryDB.model_validate(a) for a in actions]

    def add(self, action: schemas.ActionHistoryIn) -> schemas.ActionHistoryDB:  # ty:ignore[invalid-method-override]
        action_model = models.ActionHistory(**action.model_dump())
        self.session.add(action_model)
        self.session.flush()

        return schemas.ActionHistoryDB.model_validate(action_model)
