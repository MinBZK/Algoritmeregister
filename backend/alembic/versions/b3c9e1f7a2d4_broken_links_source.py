"""broken_links_source: gebroken links ook voor het Algoritmekader bijhouden

Revision ID: b3c9e1f7a2d4
Revises: 4d8f1e2a9c61
Create Date: 2026-10-01
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b3c9e1f7a2d4"
down_revision = "4d8f1e2a9c61"
branch_labels = None
depends_on = None

brokenlinksource = postgresql.ENUM("algoritmeregister", "algoritmekader", name="brokenlinksource")


def upgrade() -> None:
    brokenlinksource.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "broken_links",
        sa.Column(
            "source",
            postgresql.ENUM(name="brokenlinksource", create_type=False),
            nullable=False,
            server_default="algoritmeregister",
        ),
    )
    op.add_column("broken_links", sa.Column("ak_path", sa.VARCHAR(length=1024), nullable=True))
    op.create_index(op.f("ix_broken_links_source"), "broken_links", ["source"], unique=False)


def downgrade() -> None:
    op.execute("DELETE FROM broken_links WHERE source = 'algoritmekader'")
    op.drop_index(op.f("ix_broken_links_source"), table_name="broken_links")
    op.drop_column("broken_links", "ak_path")
    op.drop_column("broken_links", "source")
    brokenlinksource.drop(op.get_bind(), checkfirst=True)
