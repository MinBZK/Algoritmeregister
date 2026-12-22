import datetime

from pydantic import BaseModel, ConfigDict

from app.domain.enums import BrokenLinkSource
from app.schemas.misc import Language


class BrokenLink(BaseModel):
    id: int
    name: str
    lars: str | None = None
    broken_links: list[tuple[str, int | None]]
    language: Language
    create_dt: datetime.datetime
    organisation: str | None = None
    batch: int
    source: BrokenLinkSource = BrokenLinkSource.algoritmeregister
    ak_path: str | None = None

    model_config = ConfigDict(from_attributes=True)


class BrokenLinkCount(BaseModel):
    count: int
    create_dt: datetime.datetime

    model_config = ConfigDict(from_attributes=True)
