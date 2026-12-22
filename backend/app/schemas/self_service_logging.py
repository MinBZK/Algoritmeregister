import datetime

from pydantic import BaseModel, ConfigDict


class SelfServiceLoggingBase(BaseModel):
    algoritme_version_id: int
    user_id: str


class SelfServiceLoggingIn(SelfServiceLoggingBase):
    create_dt: datetime.datetime | None = None


class SelfServiceLoggingDB(SelfServiceLoggingBase):
    id: int

    model_config = ConfigDict(from_attributes=True)
