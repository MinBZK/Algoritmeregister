import os
from sqlalchemy.orm import Session
from app.db.database import SessionLocal
from app.models import Organisation
from etl.logger import get_logger
from sqlalchemy import select, update
import pandas as pd

# python -m scripts.archive.check_hierarchy

logger = get_logger(__name__)


def load_orgs(db: Session):
    stmt = select(Organisation.org_id, Organisation.parent_id)
    return db.execute(stmt).all()


def build_child_map(rows):
    child_map = {}
    for org_id, parent_id in rows:
        if parent_id:
            child_map.setdefault(parent_id, []).append(org_id)
    return child_map


def update_child_ids(db: Session, child_map):
    db.execute(update(Organisation).values(child_id=None))
    for parent_id, children in child_map.items():
        children_str = ",".join(children)
        stmt = (
            update(Organisation)
            .where(Organisation.org_id == parent_id)
            .values(child_id=children_str)
        )
        db.execute(stmt)
    db.commit()


def main():
    logger.info("Starting script for checking hierarchy.")
    # BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    # CSV_PATH = os.path.join(BASE_DIR, "combined_enriched_data.csv")
    # df = pd.read_csv(CSV_PATH, sep=";")
    # filtered = df[df["Onderdeel van"].notna() | df["Relatie met ministerie"].notna()]
    # filtered = df[df["Relatie met ministerie"].notna() & df["Onderdeel van"].isna()]
    # print(filtered)
    db = SessionLocal()
    rows = load_orgs(db)
    child_map = build_child_map(rows)
    update_child_ids(db, child_map)
    logger.info("Finished script for checking hierarchy.")


if __name__ == "__main__":
    main()
