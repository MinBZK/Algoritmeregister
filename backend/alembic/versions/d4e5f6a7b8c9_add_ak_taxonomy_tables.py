"""add_ak_taxonomy_tables

Second building block (brok 1.2) of the Algoritmekader integration: the
taxonomy vocabularies and their assignment to pages. See
the internal design notes.

The one thing worth knowing when reading this: ``ak_page_term.term_id`` uses
``ON DELETE RESTRICT``, not cascade. Deleting a taxonomy term that is still
assigned to pages must fail loudly instead of silently stripping the
classification from every page that had it — this is the only RESTRICT
relationship in the codebase so far. ``page_id`` on the same table stays
cascade: a page's assignments are meaningless once the page itself is gone.

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-07-31 14:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "d4e5f6a7b8c9"
down_revision = "c3d4e5f6a7b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ak_taxonomy_term",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "taxonomy_type",
            sa.Enum(
                "ONDERWERP",
                "LEVENSCYCLUS",
                "ROL",
                "CATEGORIE",
                "SOORT_TOEPASSING",
                "RISICOGROEP",
                "ROL_AI_ACT",
                "SYSTEEMRISICO",
                "TRANSPARANTIEVERPLICHTING",
                "OPEN_SOURCE",
                "STATUS_VEREISTE",
                name="aktaxonomytype",
            ),
            nullable=False,
        ),
        sa.Column("slug", sa.VARCHAR(length=255), nullable=False),
        sa.Column("label", sa.VARCHAR(length=512), nullable=False),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("page_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["page_id"], ["ak_page.id"], ondelete="set null"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("taxonomy_type", "slug", name="ak_taxonomy_term_type_slug_uc"),
    )
    op.create_index(
        op.f("ix_ak_taxonomy_term_id"), "ak_taxonomy_term", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_ak_taxonomy_term_taxonomy_type"),
        "ak_taxonomy_term",
        ["taxonomy_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ak_taxonomy_term_page_id"), "ak_taxonomy_term", ["page_id"], unique=False
    )

    op.create_table(
        "ak_page_term",
        sa.Column("page_id", sa.Integer(), nullable=False),
        sa.Column("term_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["page_id"], ["ak_page.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(["term_id"], ["ak_taxonomy_term.id"], ondelete="restrict"),
        sa.PrimaryKeyConstraint("page_id", "term_id"),
    )
    # Not covered by the composite PK above (that indexes page_id first): needed
    # for "how many pages use this term?", which the CMS needs to explain a
    # RESTRICT failure.
    op.create_index("ix_ak_page_term_term_id", "ak_page_term", ["term_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_ak_page_term_term_id", table_name="ak_page_term")
    op.drop_table("ak_page_term")

    op.drop_index(op.f("ix_ak_taxonomy_term_page_id"), table_name="ak_taxonomy_term")
    op.drop_index(op.f("ix_ak_taxonomy_term_taxonomy_type"), table_name="ak_taxonomy_term")
    op.drop_index(op.f("ix_ak_taxonomy_term_id"), table_name="ak_taxonomy_term")
    op.drop_table("ak_taxonomy_term")

    sa.Enum(name="aktaxonomytype").drop(op.get_bind(), checkfirst=False)
