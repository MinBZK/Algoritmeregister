from sqlalchemy import select, text

import app.models as models
from app.middleware.middleware import get_db


def test_get_db():
    """Test if the db is reachable"""
    db = next(get_db())
    assert db
    assert db.execute(text("SELECT 1"))


def test_alembic():
    """Test if the alembic has properly initialized tables"""
    db = next(get_db())
    try:
        _ = db.scalars(select(models.Algoritme)).all()
    except Exception:
        raise AssertionError()
