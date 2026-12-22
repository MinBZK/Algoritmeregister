import datetime

from sqlalchemy import VARCHAR, DateTime, ForeignKey, Integer
from sqlalchemy.ext.associationproxy import association_proxy
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class Algoritme(Base):
    __tablename__ = "algoritme"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lars: Mapped[str] = mapped_column(VARCHAR(8), nullable=True, index=True)
    organisation_id: Mapped[str] = mapped_column(
        Integer, ForeignKey("organisation.id", ondelete="cascade"), nullable=True
    )

    create_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    versions = relationship("AlgoritmeVersion", back_populates="algoritme", lazy="raise_on_sql")

    organisation = relationship("Organisation", back_populates="algoritmes", lazy="raise_on_sql")

    owner = association_proxy("organisation", "org_id")
    code = association_proxy("organisation", "code")
    org_id = association_proxy("organisation", "org_id")
    preferred_name = association_proxy("organisation", "preferred_name")
