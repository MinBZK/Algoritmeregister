"""ida_message.meta: hoe een antwoord tot stand kwam

Revision ID: c4d7e1a9b2f6
Revises: 8b41c7d2e5f3
Create Date: 2026-09-13

Intent, route, model, uitkomst en duur per beurt stonden alleen in het
[STATUS]-frame dat de brug wegliet. Zonder die kolom valt uit ida_message niet
te halen waar een onthouding of een antwoord zonder bronnen vandaan kwam.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c4d7e1a9b2f6"
down_revision = "8b41c7d2e5f3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ida_message",
        sa.Column("meta", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("ida_message", "meta")
