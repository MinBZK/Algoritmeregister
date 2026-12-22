"""add_ak_asset_review_and_source_url

Two columns on ``ak_asset`` for the AK image migration (brok 2.4 / B2).

``alt_text_needs_review`` exists because ``alt_text IS NULL`` cannot express
the case the real content is full of: an alt text that is present but useless
(``![image]``, ``![Format]``, ``![ai_lifecycle_visual_7FC0D14E-…]`` -- all four
migrated GitHub images are like this). Nulling those out to get them onto the
missing-alt-text list would throw away the only record of the source text, so
the flag carries the judgement and the text stays verbatim.

``source_url`` records where a migrated file was hotlinked from, so a re-run
can distinguish "already migrated from this URL" from "different file, same
key", and so an editor can see why an asset is in the library at all. NULL for
CMS uploads.

Both default to false/NULL, so existing rows need no backfill.

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
Create Date: 2026-08-24 10:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "d0e1f2a3b4c5"
down_revision = "c9d0e1f2a3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ak_asset",
        sa.Column(
            "alt_text_needs_review",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column("ak_asset", sa.Column("source_url", sa.VARCHAR(length=2048), nullable=True))
    # The editorial follow-up list is the only query that filters on these,
    # and it is a small table -- a partial index keeps it cheap without
    # indexing the (large majority of) rows that need no review.
    op.create_index(
        "ix_ak_asset_alt_text_needs_review",
        "ak_asset",
        ["alt_text_needs_review"],
        unique=False,
        postgresql_where=sa.text("alt_text_needs_review"),
    )


def downgrade() -> None:
    op.drop_index("ix_ak_asset_alt_text_needs_review", table_name="ak_asset")
    op.drop_column("ak_asset", "source_url")
    op.drop_column("ak_asset", "alt_text_needs_review")
