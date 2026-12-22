"""ak_asset_pdf_columns

Revision ID: d4a8f2c61e90
Revises: e4a1c9b7d2f6
Create Date: 2026-11-13 10:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

revision = "d4a8f2c61e90"
down_revision = "e4a1c9b7d2f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ak_asset", sa.Column("title", sa.VARCHAR(512), nullable=True))
    op.add_column("ak_asset", sa.Column("page_count", sa.Integer(), nullable=True))
    op.add_column("ak_asset", sa.Column("a11y_confirmed_by", sa.VARCHAR(255), nullable=True))


def downgrade() -> None:
    op.drop_column("ak_asset", "a11y_confirmed_by")
    op.drop_column("ak_asset", "page_count")
    op.drop_column("ak_asset", "title")
