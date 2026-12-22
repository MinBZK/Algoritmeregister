"""rebuild the vector columns and their triggers

Revision ID: dc89dfa5c832
Revises: 243d3a6d2320
Create Date: 2024-04-02 16:30:43.079651

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "dc89dfa5c832"
down_revision = "243d3a6d2320"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with open("alembic/scripts/rebuild_vector_columns_and_triggers.sql") as file:
        op.execute(file.read())


def downgrade() -> None:
    # No downgrade available.
    pass
