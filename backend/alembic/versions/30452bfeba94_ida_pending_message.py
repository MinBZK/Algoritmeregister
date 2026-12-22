"""ida_pending_message

Transient handoff table for the IDA widget compatibility shim. IDA's
handshake posts a visitor's question in one request and streams the answer
in a second, separate request, and production runs multiple replicas with
no session affinity -- so the question has to live somewhere between the
two besides process memory. A row here holds exactly that: one visitor's
in-flight question (NULL means the widget's welcome greeting, which takes
no LLM call) and its conversation history, keyed by the id the streaming
GET is fetched with. Rows are removed as soon as the answer has streamed;
see app/routers/public/ida.py.

Revision ID: 30452bfeba94
Revises: b1c2d3e4f5a6
Create Date: 2026-08-28 15:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "30452bfeba94"
down_revision = "b1c2d3e4f5a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ida_pending_message",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("question", sa.Text(), nullable=True),
        sa.Column(
            "history",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("streamed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "create_dt",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("ida_pending_message")
