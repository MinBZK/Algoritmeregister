"""gesprekken staan niet meer in de database

Revision ID: a7e2f4c8b9d3
Revises: c4d7e1a9b2f6
Create Date: 2026-09-14

De assistent bewaart geen gesprekken meer: de browser houdt het gesprek vast en
stuurt de laatste beurten met elke vraag mee. Daarmee vervallen de twee tabellen
voor gesprekken en de tussenrij die de vraag van het ene naar het andere request
droeg.

Let op bij het terugdraaien: ida_pending_message.conversation_id komt uit een
latere migratie (2b5c1d9e4f70) en ida_message.meta uit c4d7e1a9b2f6. Ze staan
hieronder allebei in de create, zodat downgrade de stand van vlak voor deze
migratie teruggeeft.
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "a7e2f4c8b9d3"
down_revision = "c4d7e1a9b2f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("ida_message_conversation_created_idx", table_name="ida_message")
    op.drop_table("ida_message")
    op.drop_index("ix_ida_conversation_create_dt", table_name="ida_conversation")
    op.drop_index("ix_ida_conversation_session_id", table_name="ida_conversation")
    op.drop_table("ida_conversation")
    op.drop_table("ida_pending_message")


def downgrade() -> None:
    op.create_table(
        "ida_conversation",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.VARCHAR(length=512), nullable=True),
        sa.Column(
            "create_dt", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "update_dt", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ida_conversation_session_id", "ida_conversation", ["session_id"])
    op.create_index("ix_ida_conversation_create_dt", "ida_conversation", ["create_dt"])

    op.create_table(
        "ida_message",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.VARCHAR(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("meta", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "create_dt", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["ida_conversation.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ida_message_conversation_created_idx", "ida_message", ["conversation_id", "create_dt"]
    )

    op.create_table(
        "ida_pending_message",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("question", sa.Text(), nullable=True),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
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
