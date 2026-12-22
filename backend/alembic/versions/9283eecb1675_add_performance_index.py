"""add_performance_index

Revision ID: 9283eecb1675
Revises: 077213fe71cd
Create Date: 2025-10-14 17:32:52.564990

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "9283eecb1675"
down_revision = "077213fe71cd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX idx_alg_version_state_lang_created "
        "ON algoritme_version (state, language, create_dt DESC)"
    )

    op.create_index(
        "idx_alg_version_algoritme_id",
        "algoritme_version",
        ["algoritme_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_alg_version_algoritme_id", table_name="algoritme_version")
    op.drop_index("idx_alg_version_state_lang_created", table_name="algoritme_version")
