import datetime

from sqlalchemy import VARCHAR, Boolean, DateTime, Enum, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base
from app.middleware.authorisation.config._base import Flow
from app.models.organisation_details import OrganisationDetails
from app.schemas import OrgType

from . import Algoritme


class Organisation(Base):
    __tablename__ = "organisation"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(VARCHAR(1024), nullable=False)
    type: Mapped[OrgType] = mapped_column(Enum(OrgType, name="type"), nullable=True)
    show_page: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="False")
    flow: Mapped[Flow] = mapped_column(VARCHAR, nullable=False, server_default="ictu_last")

    create_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    org_id: Mapped[str] = mapped_column(VARCHAR(1024), nullable=True, unique=True)

    official_name: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    alternative_name: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    abbreviation: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    roo_type: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    part_of: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    relation_with_ministry: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    tooi_uri: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    kvk_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    organisation_code: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    tooi_uri_regional_collaboration_body: Mapped[str | None] = mapped_column(
        VARCHAR(1024), nullable=True
    )
    label: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    official_name_with_type: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    official_name_without_type: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    official_name_for_sorting: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    preferred_name_without_type: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    preferred_name_including_type: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    preferred_name_for_sorting: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    tooi_alternative_name: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    last_updated_dt_tooi: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=True, server_default=None
    )
    parent_id: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    child_id: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)

    # Pre-computed hierarchy stats (updated when algorithms are published/retracted)
    has_published_descendants: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="False"
    )
    descendant_algorithm_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    has_navigable_children: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="False"
    )

    algoritmes: Mapped[list[Algoritme]] = relationship(
        "Algoritme", back_populates="organisation", lazy="raise_on_sql"
    )

    organisation_details: Mapped[list[OrganisationDetails]] = relationship(
        "OrganisationDetails", back_populates="organisation", lazy="raise_on_sql"
    )
