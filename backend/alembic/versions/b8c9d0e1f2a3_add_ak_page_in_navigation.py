"""add_ak_page_in_navigation

Splits "does this page belong in the sidebar" off from the ``hide_*`` display
flags on ``ak_page``.

The source frontmatter uses ``hide: [navigation]`` to mean "do not render the
navigation column *while viewing this page*" — a MkDocs Material display
instruction. What actually keeps the ~199 vereisten/maatregelen/hulpmiddelen out
of the navigation is ``mkdocs.yml`` ``nav:``, which simply does not list them.
The two are not the same statement: nine pages carry ``hide: navigation`` while
belonging in the sidebar, among them the AK homepage and six section index
pages. Filtering the tree on ``hide_navigation`` would drop exactly those.

``in_navigation`` is therefore filled from ``nav:`` membership by the importer
(brok 2.3) and edited in the CMS afterwards; ``hide_navigation`` keeps its
original per-page display meaning. See the internal design notes, A1.

Existing rows default to True: at this point only ak_page structure exists, no
content has been imported yet.

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-07-31 21:30:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "b8c9d0e1f2a3"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ak_page",
        sa.Column("in_navigation", sa.Boolean(), server_default="true", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("ak_page", "in_navigation")
