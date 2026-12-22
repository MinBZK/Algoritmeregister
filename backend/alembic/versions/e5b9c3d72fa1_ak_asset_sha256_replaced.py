"""ak_asset_sha256_replaced

Revision ID: e5b9c3d72fa1
Revises: d4a8f2c61e90
Create Date: 2026-11-13 14:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

revision = "e5b9c3d72fa1"
down_revision = "d4a8f2c61e90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ak_asset", sa.Column("content_sha256", sa.CHAR(64), nullable=True))
    op.add_column("ak_asset", sa.Column("replaced_dt", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_ak_asset_content_sha256", "ak_asset", ["content_sha256"])


def downgrade() -> None:
    op.drop_index("ix_ak_asset_content_sha256", table_name="ak_asset")
    op.drop_column("ak_asset", "replaced_dt")
    op.drop_column("ak_asset", "content_sha256")
