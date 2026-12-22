import datetime

from app.crud.ak_page import AkPageRepository
from app.db.database import SessionLocal
from app.utils.logger import get_logger

# python -m etl.jobs.remove_expired_ak_previews

# Removes CMS "Voorbeeld op website" snapshots (ak_page_preview) whose link has
# expired. Creating a new preview already clears expired rows; this catches
# the ones left behind after the last click of the day.

logger = get_logger(__name__)


def main():
    db = SessionLocal()
    try:
        removed = AkPageRepository(db).delete_expired_previews(datetime.datetime.now(datetime.UTC))
        db.commit()
        logger.info(f"Removed {removed} expired AK page previews")
    finally:
        db.close()


if __name__ == "__main__":
    main()
