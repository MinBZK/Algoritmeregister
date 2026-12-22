from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import schemas
from app.models.precomputed_values import PrecomputedValues
from app.schemas.misc import Language

from .index import IRepository


class PreComputedValuesRepository(
    IRepository[schemas.PrecomputedValueIn, schemas.PrecomputedValue]
):
    def __init__(self, session: Session):
        self.session = session

    def add(self, item: schemas.PrecomputedValueIn) -> schemas.PrecomputedValue:
        precomputed_values = PrecomputedValues(**item.model_dump())
        self.session.add(precomputed_values)
        self.session.commit()
        return schemas.PrecomputedValue.model_validate(precomputed_values)

    def get_all(self) -> list[schemas.PrecomputedValue]:
        actions = self.session.scalars(select(PrecomputedValues)).all()
        return [schemas.PrecomputedValue.model_validate(a) for a in actions]

    def delete_by_key(self, key: str):
        stmt = delete(PrecomputedValues).where(PrecomputedValues.key == key)
        self.session.execute(stmt)
        self.session.commit()

    def get_highlighted_values(self, lang: Language) -> list[schemas.HighlightedAlgorithmResponse]:
        stmt = (
            select(PrecomputedValues)
            .where(PrecomputedValues.language == lang)
            .order_by(PrecomputedValues.create_dt.desc())
        )
        precomputed_values = self.session.scalars(stmt).first()
        if precomputed_values:
            return [
                schemas.HighlightedAlgorithmResponse(**item) for item in precomputed_values.value
            ]
        else:
            raise HTTPException(status_code=404, detail="Geen precomputed values gevonden.")
