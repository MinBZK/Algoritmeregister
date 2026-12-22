"""ida_pending_message remembers its conversation

Revision ID: 2b5c1d9e4f70
Revises: 1374908175ca
Create Date: 2026-09-01

Het antwoord wordt in een tweede request gestreamd, die op een andere pod kan
landen. Waar dat antwoord bij hoort hoort dus in de rij te staan.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "2b5c1d9e4f70"
down_revision = "1374908175ca"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ida_pending_message",
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("ida_pending_message", "conversation_id")
