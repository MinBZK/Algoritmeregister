"""rag_chunk.source_id en rag_entity-ids zo lang als organisation.code

Organisatiecodes zijn tot 156 tekens ("college-voor-de-toelating-van-
gewasbeschermingsmiddelen-en-biociden"); VARCHAR(64) liet het indexeren van die
organisaties en van hun algoritmes mislukken. Het verbreden van een varchar is in
Postgres alleen metadata: geen herschrijving, geen dataverlies.

Revision ID: 8b41c7d2e5f3
Revises: 3d6b8f2a91c4
Create Date: 2026-09-10 19:30:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "8b41c7d2e5f3"
down_revision = "3d6b8f2a91c4"
branch_labels = None
depends_on = None

_COLUMNS = (
    ("rag_chunk", "source_id", False),
    ("rag_entity", "entity_id", False),
    ("rag_entity", "organisation_code", True),
)


def upgrade() -> None:
    for table, column, nullable in _COLUMNS:
        op.alter_column(
            table,
            column,
            type_=sa.VARCHAR(1024),
            existing_type=sa.VARCHAR(64),
            existing_nullable=nullable,
        )


def downgrade() -> None:
    # Faalt zolang er een waarde langer dan 64 tekens staat; die rijen eerst herindexeren
    # of verwijderen.
    for table, column, nullable in _COLUMNS:
        op.alter_column(
            table,
            column,
            type_=sa.VARCHAR(64),
            existing_type=sa.VARCHAR(1024),
            existing_nullable=nullable,
        )
