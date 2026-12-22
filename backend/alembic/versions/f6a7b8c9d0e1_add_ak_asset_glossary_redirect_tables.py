"""add_ak_asset_glossary_redirect_tables

Fourth building block (brok 1.4) of the Algoritmekader integration, and the
last one that builds on ``ak_page`` in Fase 1 (brok 1.5 covers
``ar_content_*`` and runs independently). See
the internal design notes.

Three tables, none of them related to each other: they land together because
they come from the same frontmatter migration, not because they share a
structure.

* ``ak_page_redirect.page_id`` cascades, like ``ak_page_relation`` in
  brok 1.3: a redirect to a page that no longer exists is meaningless.
  ``old_path`` is UNIQUE rather than merely indexed — that constraint is
  also the index the lookup needs.
* ``ak_asset`` and ``ak_glossary_term`` have no foreign key to ``ak_page`` at
  all: assets are referenced from markdown bodies by ``storage_key``, and the
  glossary is appended to every page by ``pymdownx.snippets``, not assigned
  per page.

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-07-31 18:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "f6a7b8c9d0e1"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ak_page_redirect",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("old_path", sa.VARCHAR(length=1024), nullable=False),
        sa.Column("page_id", sa.Integer(), nullable=False),
        sa.Column(
            "reason",
            sa.Enum("MIGRATION", "MOVE", "RENAME", name="akpageredirectreason"),
            nullable=False,
        ),
        sa.Column(
            "create_dt",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["page_id"], ["ak_page.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("old_path", name="ak_page_redirect_old_path_uc"),
    )
    op.create_index(op.f("ix_ak_page_redirect_id"), "ak_page_redirect", ["id"], unique=False)
    op.create_index(
        op.f("ix_ak_page_redirect_page_id"), "ak_page_redirect", ["page_id"], unique=False
    )

    op.create_table(
        "ak_asset",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.VARCHAR(length=512), nullable=False),
        sa.Column("original_path", sa.VARCHAR(length=1024), nullable=False),
        sa.Column("filename", sa.VARCHAR(length=512), nullable=False),
        sa.Column("mime_type", sa.VARCHAR(length=255), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("alt_text", sa.Text(), nullable=True),
        sa.Column("is_decorative", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("uploaded_by", sa.VARCHAR(length=255), nullable=True),
        sa.Column(
            "create_dt",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key", name="ak_asset_storage_key_uc"),
    )
    op.create_index(op.f("ix_ak_asset_id"), "ak_asset", ["id"], unique=False)

    op.create_table(
        "ak_glossary_term",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("term", sa.VARCHAR(length=512), nullable=False),
        sa.Column("definition", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("term", name="ak_glossary_term_term_uc"),
    )
    op.create_index(op.f("ix_ak_glossary_term_id"), "ak_glossary_term", ["id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_ak_glossary_term_id"), table_name="ak_glossary_term")
    op.drop_table("ak_glossary_term")

    op.drop_index(op.f("ix_ak_asset_id"), table_name="ak_asset")
    op.drop_table("ak_asset")

    op.drop_index(op.f("ix_ak_page_redirect_page_id"), table_name="ak_page_redirect")
    op.drop_index(op.f("ix_ak_page_redirect_id"), table_name="ak_page_redirect")
    op.drop_table("ak_page_redirect")

    sa.Enum(name="akpageredirectreason").drop(op.get_bind(), checkfirst=False)
