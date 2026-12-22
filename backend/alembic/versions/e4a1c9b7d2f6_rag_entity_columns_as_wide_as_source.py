"""rag_entity-kolommen zo breed als hun bron in algoritme_version

Revision ID: e4a1c9b7d2f6
Revises: c7e2a9d41b58
Create Date: 2026-11-12 10:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "e4a1c9b7d2f6"
down_revision = "c7e2a9d41b58"
branch_labels = None
depends_on = None

_COLUMNS = (
    ("organisation_name", 512, True),
    ("status", 64, True),
    ("category", 256, True),
    ("type", 256, True),
)


def upgrade() -> None:
    for column, old_length, nullable in _COLUMNS:
        op.alter_column(
            "rag_entity",
            column,
            type_=sa.VARCHAR(1024),
            existing_type=sa.VARCHAR(old_length),
            existing_nullable=nullable,
        )


def downgrade() -> None:
    # Faalt zolang er een langere waarde staat; die rijen eerst herindexeren of verwijderen.
    for column, old_length, nullable in _COLUMNS:
        op.alter_column(
            "rag_entity",
            column,
            type_=sa.VARCHAR(old_length),
            existing_type=sa.VARCHAR(1024),
            existing_nullable=nullable,
        )
