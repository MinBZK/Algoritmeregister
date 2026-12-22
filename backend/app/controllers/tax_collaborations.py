from sqlalchemy.orm import Session

from app.controllers.grouped_map import get_grouped_map
from app.schemas.organization import OrganisationGovernmental

CSV_PATH = "etl/figures/csv/Belastingsamenwerkingen.csv"


def get_tax_collaborations(db: Session) -> list[OrganisationGovernmental]:
    """Tax-collaboration map: one row per member gemeente (see get_grouped_map)."""
    return get_grouped_map(db, CSV_PATH)
