"""add_ak_relation_source_exception_tables

Third building block (brok 1.3) of the Algoritmekader integration: the
level-3 cross-reference graph and two small citation tables. See
the internal design notes.

Two things worth knowing when reading this:

* ``ak_page_relation.relation_type`` reuses the ``akpagetype`` enum created in
  ``c3d4e5f6a7b8`` (``create_type=False`` below) instead of defining a new
  enum with the same two values — it describes what kind of page is being
  pointed to, the same concept as a page's own type.
* Both foreign keys on ``ak_page_relation`` cascade, unlike the RESTRICT on
  ``ak_page_term.term_id``: a reference to a page that no longer exists is
  meaningless, not something worth preserving.

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-07-31 16:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision = "e5f6a7b8c9d0"
down_revision = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ak_page_relation",
        sa.Column("from_page_id", sa.Integer(), nullable=False),
        sa.Column("to_page_id", sa.Integer(), nullable=False),
        sa.Column(
            "relation_type",
            postgresql.ENUM(
                "SECTION",
                "PAGE",
                "VEREISTE",
                "MAATREGEL",
                "HULPMIDDEL",
                name="akpagetype",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["from_page_id"], ["ak_page.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(["to_page_id"], ["ak_page.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("from_page_id", "to_page_id", "relation_type"),
        sa.CheckConstraint("from_page_id <> to_page_id", name="ak_page_relation_no_self_ck"),
    )
    # Composite PK indexes (from_page_id, ...) first; the reverse direction
    # ("what points to this page?") needs its own index.
    op.create_index(
        "ix_ak_page_relation_to_page_id", "ak_page_relation", ["to_page_id"], unique=False
    )

    op.create_table(
        "ak_page_source",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("page_id", sa.Integer(), nullable=False),
        sa.Column("source_key", sa.VARCHAR(length=255), nullable=False),
        sa.Column("source_value", sa.VARCHAR(length=512), nullable=False),
        sa.ForeignKeyConstraint(["page_id"], ["ak_page.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ak_page_source_id"), "ak_page_source", ["id"], unique=False)
    op.create_index(op.f("ix_ak_page_source_page_id"), "ak_page_source", ["page_id"], unique=False)

    op.create_table(
        "ak_page_exception",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("page_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("expression", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["page_id"], ["ak_page.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ak_page_exception_id"), "ak_page_exception", ["id"], unique=False)
    op.create_index(
        op.f("ix_ak_page_exception_page_id"), "ak_page_exception", ["page_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_ak_page_exception_page_id"), table_name="ak_page_exception")
    op.drop_index(op.f("ix_ak_page_exception_id"), table_name="ak_page_exception")
    op.drop_table("ak_page_exception")

    op.drop_index(op.f("ix_ak_page_source_page_id"), table_name="ak_page_source")
    op.drop_index(op.f("ix_ak_page_source_id"), table_name="ak_page_source")
    op.drop_table("ak_page_source")

    op.drop_index("ix_ak_page_relation_to_page_id", table_name="ak_page_relation")
    op.drop_table("ak_page_relation")
