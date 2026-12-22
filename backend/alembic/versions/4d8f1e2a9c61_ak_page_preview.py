"""ak_page_preview: tijdelijke voorbeeldweergave van CMS-tekst op de publieke site

Revision ID: 4d8f1e2a9c61
Revises: a7e2f4c8b9d3
Create Date: 2026-09-16

De CMS-knop "Voorbeeld op website" bewaart de gerenderde editortekst hier
onder een willekeurig token, zodat de publieke pagina hem in de echte opmaak
kan tonen zonder dat er iets is opgeslagen of gepubliceerd.
"""

import sqlalchemy as sa
from alembic import op

revision = "4d8f1e2a9c61"
down_revision = "a7e2f4c8b9d3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ak_page_preview",
        sa.Column("token", sa.VARCHAR(length=64), nullable=False),
        sa.Column("page_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.VARCHAR(length=1024), nullable=True),
        sa.Column("body_html", sa.Text(), nullable=True),
        sa.Column("created_by", sa.VARCHAR(length=255), nullable=True),
        sa.Column("expires_dt", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["page_id"], ["ak_page.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("token"),
    )
    op.create_index(
        op.f("ix_ak_page_preview_page_id"), "ak_page_preview", ["page_id"], unique=False
    )
    op.create_index(
        op.f("ix_ak_page_preview_expires_dt"), "ak_page_preview", ["expires_dt"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_ak_page_preview_expires_dt"), table_name="ak_page_preview")
    op.drop_index(op.f("ix_ak_page_preview_page_id"), table_name="ak_page_preview")
    op.drop_table("ak_page_preview")
