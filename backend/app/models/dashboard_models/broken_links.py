import datetime

from sqlalchemy import JSON, VARCHAR, DateTime, Enum, Integer
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.database import Base
from app.domain.enums import BrokenLinkSource
from app.schemas.misc import Language


class BrokenLinks(Base):
    __tablename__ = "broken_links"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lars: Mapped[str] = mapped_column(VARCHAR(8), nullable=True, index=True)
    name: Mapped[str | None] = mapped_column(VARCHAR(1024))
    organisation: Mapped[str | None] = mapped_column(VARCHAR(1024))
    language: Mapped[Language] = mapped_column(Enum(Language), nullable=False)
    batch: Mapped[int] = mapped_column(Integer, nullable=False)
    broken_links: Mapped[list[str] | None] = mapped_column(JSON)
    source: Mapped[BrokenLinkSource] = mapped_column(
        Enum(BrokenLinkSource),
        nullable=False,
        server_default=BrokenLinkSource.algoritmeregister.name,
        index=True,
    )
    ak_path: Mapped[str | None] = mapped_column(VARCHAR(1024))
    create_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
