"""add_ak_page_cms_owned

Marks a page as owned by the CMS rather than by the markdown source.

The importer publishes every page it touches (``import_algoritmekader.py``,
``_write_node``). That was safe only while no editorial drafts could exist. With
the CMS editor (brok 4.2/4.3) a re-import would otherwise overwrite a draft and
republish the source version, silently.

Rather than refusing to run at all, the importer skips pages flagged here, so
source-driven and CMS-driven pages can coexist during the migration period. The
prune-pass skips them too: a CMS page keeps the MIGRATION redirect from its
original import, so deleting the source file would otherwise delete the page
including its revision history.

A dedicated column rather than inferring from ``ak_page_revision.edited_by``:
metadata-only edits (e.g. toggling ``hide_toc``) write no revision at all and
would go unnoticed, and a string comparison against the importer's name breaks
silently if that name ever changes.

Existing rows default to False: everything imported so far stays source-managed,
exactly as before.

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
Create Date: 2026-08-10 15:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "c9d0e1f2a3b4"
down_revision = "b8c9d0e1f2a3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ak_page",
        sa.Column("cms_owned", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("ak_page", "cms_owned")
