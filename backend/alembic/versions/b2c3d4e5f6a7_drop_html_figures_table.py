"""drop_html_figures_table

The html_figures table cached pre-rendered dashboard chart snippets. The
dashboard now renders its charts interactively (Highcharts) and no longer uses
these cached snippets, so the table and its ETL job (generate_html_figures) are
no longer used.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-06-11 12:00:00.000000

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("html_figures")


def downgrade() -> None:
    op.create_table(
        "html_figures",
        sa.Column("id", sa.Integer, primary_key=True, index=True),
        sa.Column(
            "date",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("html", sa.TEXT, nullable=False),
        sa.Column("most_recent", sa.Boolean, nullable=False),
        sa.Column("static_data", sa.JSON, nullable=True),
    )
