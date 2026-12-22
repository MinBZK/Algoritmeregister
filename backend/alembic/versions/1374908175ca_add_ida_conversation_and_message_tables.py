"""add ida conversation and message tables

Revision ID: 1374908175ca
Revises: 30452bfeba94
Create Date: 2026-09-01

Gesprekken van de assistent horen bij een browser, niet bij een account: de
assistent is anoniem. session_id komt uit een sessie-cookie. Rijen worden na
30 dagen opgeruimd; de index op create_dt houdt die opruiming goedkoop.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "1374908175ca"
down_revision = "30452bfeba94"
branch_labels = None
depends_on = None


def upgrade() -> None:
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
        sa.Column(
            "create_dt", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["ida_conversation.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ida_message_conversation_created_idx", "ida_message", ["conversation_id", "create_dt"]
    )


def downgrade() -> None:
    op.drop_index("ida_message_conversation_created_idx", table_name="ida_message")
    op.drop_table("ida_message")
    op.drop_index("ix_ida_conversation_create_dt", table_name="ida_conversation")
    op.drop_index("ix_ida_conversation_session_id", table_name="ida_conversation")
    op.drop_table("ida_conversation")
