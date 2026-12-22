from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.settings import Settings
from common.database_url import get_database_url

SQLALCHEMY_DATABASE_URL = get_database_url()


env_settings = Settings()

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    echo=env_settings.enable_debug,
    max_overflow=40,
    pool_timeout=10,
    pool_pre_ping=True,
    pool_recycle=3600,
    connect_args={"connect_timeout": 10, "keepalives_idle": 30, "keepalives": 1},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass
