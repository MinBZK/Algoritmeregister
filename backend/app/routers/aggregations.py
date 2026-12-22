from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.resource import Columns
from app.core.settings import Settings
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.middleware.middleware import get_db
from app.utils.logger import get_logger

router = APIRouter(tags=["Aggregations"])
logger = get_logger(__name__)
env_settings = Settings()


class Column(BaseModel):
    column_name: str
    is_nullable: str


@router.get(
    "/columns/",
    response_model=list[Column],
    dependencies=[Depends(Authoriser(AuthType.BaseOnly))],
)
def get_columns(db: Annotated[Session, Depends(get_db)]):
    skip_columns = [
        "algoritme_id",
        "id",
        "create_dt",
        "published",
        "released",
        "preview_active",
        "language",
    ]
    skip_columns_statement = [f"AND column_name != '{column}' " for column in skip_columns]
    stmt = text(f"""SELECT column_name, is_nullable
        FROM information_schema.columns
        WHERE table_schema = 'public'
        AND table_name = 'algoritme_version'
        {" ".join(skip_columns_statement)}
        ORDER BY ordinal_position
        """)  # noqa: S608 -- skip_columns is a literal list above
    results = db.execute(stmt).all()

    output = [{"column_name": r[0], "is_nullable": r[1]} for r in results]
    return output


@router.get(
    "/db-count/{column}",
    dependencies=[Depends(Authoriser(AuthType.BaseOnly))],
)
def get_count_per_type(column: Columns, db: Annotated[Session, Depends(get_db)]):
    if column is Columns.all:
        # "GROUP BY *" is not SQL; this used to surface as a 500.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "COLUMN_NOT_COUNTABLE")
    stmt = text(f"""
            SELECT count(1), {column.value} as descriptor
            FROM algoritme_version
            WHERE state = 'PUBLISHED'
            AND language='NLD'
            GROUP BY {column.value}
            ORDER BY count(1) desc
            LIMIT 20
        """)  # noqa: S608
    results = db.execute(stmt).all()

    output = [{"count": r[0], "descriptor": r[1]} for r in results]

    return output


@router.get(
    "/completeness/",
    dependencies=[Depends(Authoriser(AuthType.BaseOnly))],
)
def get_count_with_filled_columns(
    db: Annotated[Session, Depends(get_db)],
    columns: Annotated[list[Columns] | None, Query()] = None,
) -> int:
    column_keys = [c.value for c in columns] if columns else None
    return AlgoritmeVersionRepository(db).count_published_with_filled_columns(column_keys)
