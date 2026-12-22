"""add_ar_content_field_is_html

Brok 4.4 of the Algoritmekader/AR integration: whether an AR field's body is
rich HTML (v-html on the public site) or plain text is a property of *where*
frontend/app/ renders it, not something derivable from the field itself --
see backend/app/domain/ar_content.py's RICH_TEXT_FIELDS classification table.

For the ~108 fields the migration script imports, this column is filled from
that classification table at import time. For a field an editor creates
through the CMS after that, there is no existing p() call site to classify
from, so the editor chooses explicitly at creation time. Either way the
column, not a live re-derivation, is the source of truth once a field
exists -- see the internal design notes, "Scoping 4.4".

Revision ID: e1f2a3b4c5d6
Revises: d0e1f2a3b4c5
Create Date: 2026-08-13 00:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "e1f2a3b4c5d6"
down_revision = "d0e1f2a3b4c5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ar_content_field",
        sa.Column("is_html", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("ar_content_field", "is_html")
