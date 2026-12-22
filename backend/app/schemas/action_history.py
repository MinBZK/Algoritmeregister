import datetime

from pydantic import BaseModel, ConfigDict

from .misc import OperationEnum


class ActionHistoryBase(BaseModel):
    algoritme_version_id: int
    operation: OperationEnum
    user_id: str


class ActionHistoryIn(ActionHistoryBase):
    create_dt: datetime.datetime | None = None


class ActionHistoryDB(ActionHistoryBase):
    id: int

    model_config = ConfigDict(from_attributes=True)
