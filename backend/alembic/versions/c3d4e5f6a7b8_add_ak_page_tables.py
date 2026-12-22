"""add_ak_page_tables

First building block (brok 1.1) of the Algoritmekader integration: the page tree
and its content revisions. See the internal design notes.

Two things worth knowing when reading this:

* ``ak_page.published_revision_id`` and ``ak_page_revision.page_id`` reference
  each other, so the tables cannot both be created with their foreign keys in
  place. The circular one is added afterwards with ``create_foreign_key`` and
  dropped first on the way down.
* ``depth`` has a lower bound but deliberately no upper bound: nesting is
  unrestricted. The three levels the current content uses are a property of that
  content, not a rule of the schema.
* ``UNIQUE(parent_id, slug)`` alone does not protect root pages: NULL <> NULL
  in SQL, so every ``parent_id IS NULL`` row is distinct regardless of slug.
  Verified against a live database (two root pages with the same slug both
  inserted without error) before adding the partial index that closes it.

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-07-31 12:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision = "c3d4e5f6a7b8"
down_revision = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ak_page",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column(
            "page_type",
            sa.Enum(
                "SECTION",
                "PAGE",
                "VEREISTE",
                "MAATREGEL",
                "HULPMIDDEL",
                name="akpagetype",
            ),
            nullable=False,
        ),
        sa.Column("slug", sa.VARCHAR(length=255), nullable=False),
        sa.Column("path", sa.VARCHAR(length=1024), nullable=False),
        sa.Column("urn", sa.VARCHAR(length=255), nullable=True),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("depth", sa.Integer(), server_default="1", nullable=False),
        sa.Column("hide_navigation", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("hide_toc", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("hide_path", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("allow_excel_export", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("external_url", sa.VARCHAR(length=1024), nullable=True),
        sa.Column("published_revision_id", sa.Integer(), nullable=True),
        sa.Column("vector", postgresql.TSVECTOR(), nullable=True),
        sa.Column(
            "create_dt",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "update_dt",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["parent_id"], ["ak_page.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("path", name="ak_page_path_uc"),
        sa.UniqueConstraint("parent_id", "slug", name="ak_page_parent_slug_uc"),
        sa.CheckConstraint("depth >= 1", name="ak_page_depth_ck"),
    )
    op.create_index(op.f("ix_ak_page_id"), "ak_page", ["id"], unique=False)
    op.create_index(op.f("ix_ak_page_parent_id"), "ak_page", ["parent_id"], unique=False)
    op.create_index(op.f("ix_ak_page_page_type"), "ak_page", ["page_type"], unique=False)
    op.create_index(op.f("ix_ak_page_urn"), "ak_page", ["urn"], unique=False)
    # Partial: many pages have no urn, and multiple NULLs must coexist.
    op.create_index(
        "ak_page_urn_uq",
        "ak_page",
        ["urn"],
        unique=True,
        postgresql_where=sa.text("urn IS NOT NULL"),
    )
    # Partial: UNIQUE(parent_id, slug) does not cover root pages, since every
    # NULL parent_id counts as distinct in SQL. This closes that gap.
    op.create_index(
        "ak_page_root_slug_uq",
        "ak_page",
        ["slug"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NULL"),
    )

    op.create_table(
        "ak_page_revision",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("page_id", sa.Integer(), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.VARCHAR(length=512), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("toelichting", sa.Text(), nullable=True),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("body_html", sa.Text(), nullable=True),
        sa.Column("rendered_dt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("edited_by", sa.VARCHAR(length=255), nullable=True),
        sa.Column("edit_comment", sa.VARCHAR(length=1024), nullable=True),
        sa.Column(
            "create_dt",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["page_id"], ["ak_page.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("page_id", "revision_number", name="ak_page_revision_number_uc"),
    )
    op.create_index(op.f("ix_ak_page_revision_id"), "ak_page_revision", ["id"], unique=False)
    op.create_index(
        op.f("ix_ak_page_revision_page_id"), "ak_page_revision", ["page_id"], unique=False
    )

    # Added last: ak_page_revision has to exist before ak_page can point at it.
    op.create_foreign_key(
        "ak_page_published_revision_fk",
        "ak_page",
        "ak_page_revision",
        ["published_revision_id"],
        ["id"],
        ondelete="set null",
    )


def downgrade() -> None:
    # Break the cycle first, otherwise neither table can be dropped.
    op.drop_constraint("ak_page_published_revision_fk", "ak_page", type_="foreignkey")

    op.drop_index(op.f("ix_ak_page_revision_page_id"), table_name="ak_page_revision")
    op.drop_index(op.f("ix_ak_page_revision_id"), table_name="ak_page_revision")
    op.drop_table("ak_page_revision")

    op.drop_index("ak_page_root_slug_uq", table_name="ak_page")
    op.drop_index("ak_page_urn_uq", table_name="ak_page")
    op.drop_index(op.f("ix_ak_page_urn"), table_name="ak_page")
    op.drop_index(op.f("ix_ak_page_page_type"), table_name="ak_page")
    op.drop_index(op.f("ix_ak_page_parent_id"), table_name="ak_page")
    op.drop_index(op.f("ix_ak_page_id"), table_name="ak_page")
    op.drop_table("ak_page")

    sa.Enum(name="akpagetype").drop(op.get_bind(), checkfirst=False)
