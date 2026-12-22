"""rag_entity: één kaart per publicatie en per organisatie

Revision ID: 9172dc839387
Revises: f8251f0eb49b
Create Date: 2026-09-08

Opzoeken, filteren op organisatie, vergelijken en ontdubbelen werken op het
niveau van een record, niet van een tekstfragment. Daarom een eigen tabel met
metadata-kolommen naast de kaart en haar embedding.
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = "9172dc839387"
down_revision = "f8251f0eb49b"
branch_labels = None
depends_on = None

_TSV = (
    "setweight(to_tsvector('NLD'::regconfig, title), 'A') || "
    "setweight(to_tsvector('NLD'::regconfig, card), 'B')"
)


def upgrade() -> None:
    op.create_table(
        "rag_entity",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entity_type", sa.String(16), nullable=False),
        sa.Column("entity_id", sa.String(64), nullable=False),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("organisation_code", sa.String(64), nullable=True),
        sa.Column("organisation_name", sa.String(512), nullable=True),
        sa.Column("status", sa.String(64), nullable=True),
        sa.Column("category", sa.String(256), nullable=True),
        sa.Column("type", sa.String(256), nullable=True),
        sa.Column("path", sa.String(1024), nullable=False),
        sa.Column("card", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(1536), nullable=False),
        sa.Column(
            "update_dt", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("entity_type IN ('publication','organisation')", name="rag_entity_type_ck"),
        sa.UniqueConstraint("entity_type", "entity_id", name="rag_entity_identity_uc"),
    )
    op.execute(f"ALTER TABLE rag_entity ADD COLUMN card_tsv tsvector GENERATED ALWAYS AS ({_TSV}) STORED")
    op.create_index("rag_entity_org_idx", "rag_entity", ["entity_type", "organisation_code"])
    op.create_index(
        "rag_entity_embedding_idx",
        "rag_entity",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.create_index("rag_entity_card_tsv_gin", "rag_entity", ["card_tsv"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_table("rag_entity")
