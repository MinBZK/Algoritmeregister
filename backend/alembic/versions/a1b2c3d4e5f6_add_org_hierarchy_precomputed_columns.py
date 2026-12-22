"""add_org_hierarchy_precomputed_columns

Revision ID: a1b2c3d4e5f6
Revises: 9283eecb1675
Create Date: 2026-01-28 12:00:00.000000

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "a1b2c3d4e5f6"
down_revision = "9283eecb1675"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add index on parent_id for faster hierarchical queries
    op.create_index(
        "idx_organisation_parent_id",
        "organisation",
        ["parent_id"],
        unique=False,
    )

    # Add pre-computed columns for hierarchy stats
    op.add_column(
        "organisation",
        sa.Column(
            "has_published_descendants",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
    )
    op.add_column(
        "organisation",
        sa.Column(
            "descendant_algorithm_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "organisation",
        sa.Column(
            "has_navigable_children",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
    )


def downgrade() -> None:
    op.drop_column("organisation", "has_navigable_children")
    op.drop_column("organisation", "descendant_algorithm_count")
    op.drop_column("organisation", "has_published_descendants")
    op.drop_index("idx_organisation_parent_id", table_name="organisation")
