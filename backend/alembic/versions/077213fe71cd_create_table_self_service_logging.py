"""self_service_logging table

Revision ID: 077213fe71cd
Revises: 02307b00ee08
Create Date: 2025-09-24 15:59:27.733065

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "077213fe71cd"
down_revision = "02307b00ee08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "self_service_logging",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("algoritme_version_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.String(length=1024), nullable=False),
        sa.Column(
            "create_dt",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("self_service_logging")
