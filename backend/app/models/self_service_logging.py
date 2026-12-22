import datetime

from sqlalchemy import VARCHAR, DateTime, Integer
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.database import Base


class SelfServiceLogging(Base):
    __tablename__ = "self_service_logging"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    algoritme_version_id: Mapped[int] = mapped_column(Integer, nullable=False)
    user_id: Mapped[str] = mapped_column(VARCHAR(1024), nullable=False)
    create_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
