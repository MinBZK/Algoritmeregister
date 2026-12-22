"""ak_chunk wordt rag_chunk: één tabel voor elke bron

Revision ID: f8251f0eb49b
Revises: 3c7e2a1b8d40
Create Date: 2026-09-08

Twee FK-kolommen met een XOR-constraint passen niet bij zes brontypes. De bron
wordt (source_type, source_id); cascade-delete verhuist naar de indexer. Paden
worden volledige publieke paden, zodat chat.py geen prefix meer hoeft te raden.
"""

import sqlalchemy as sa
from alembic import op

revision = "f8251f0eb49b"
down_revision = "3c7e2a1b8d40"
branch_labels = None
depends_on = None

_TSV = (
    "setweight(to_tsvector('NLD'::regconfig, coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('NLD'::regconfig, context), 'B') || "
    "setweight(to_tsvector('NLD'::regconfig, content), 'B')"
)
_TYPES = "('ak_page','ak_glossary','publication','organisation','sjabloon','ar_content')"


def upgrade() -> None:
    op.rename_table("ak_chunk", "rag_chunk")
    op.add_column("rag_chunk", sa.Column("source_id", sa.String(64), nullable=True))
    op.add_column(
        "rag_chunk", sa.Column("context", sa.Text(), nullable=False, server_default="")
    )
    op.execute(
        "UPDATE rag_chunk SET source_type = 'ak_page', source_id = ak_page_id::text "
        "WHERE ak_page_id IS NOT NULL"
    )
    op.execute(
        "UPDATE rag_chunk SET source_type = 'ak_glossary', source_id = glossary_term_id::text "
        "WHERE glossary_term_id IS NOT NULL"
    )
    op.execute(
        "UPDATE rag_chunk SET path = '/nl/algoritmekader' || path "
        "WHERE path IS NOT NULL AND path NOT LIKE '/nl/%'"
    )
    op.execute("UPDATE rag_chunk SET path = '/nl/algoritmekader' WHERE path = '/nl/algoritmekader/index'")
    op.alter_column("rag_chunk", "source_id", nullable=False)

    op.execute("ALTER TABLE rag_chunk DROP CONSTRAINT ak_chunk_one_source_ck")
    op.drop_index("ak_chunk_page_field_index_uc", table_name="rag_chunk")
    op.drop_index("ak_chunk_glossary_index_uc", table_name="rag_chunk")
    op.drop_column("rag_chunk", "ak_page_id")
    op.drop_column("rag_chunk", "glossary_term_id")
    op.execute("ALTER TABLE rag_chunk DROP CONSTRAINT IF EXISTS ak_chunk_revision_id_fkey")

    op.execute(f"ALTER TABLE rag_chunk ADD CONSTRAINT rag_chunk_source_type_ck CHECK (source_type IN {_TYPES})")
    op.create_unique_constraint(
        "rag_chunk_source_field_index_uc",
        "rag_chunk",
        ["source_type", "source_id", "field", "chunk_index"],
    )
    op.create_index("ix_rag_chunk_source_type", "rag_chunk", ["source_type"])

    op.drop_column("rag_chunk", "content_tsv")
    op.execute(f"ALTER TABLE rag_chunk ADD COLUMN content_tsv tsvector GENERATED ALWAYS AS ({_TSV}) STORED")
    op.create_index("rag_chunk_content_tsv_gin", "rag_chunk", ["content_tsv"], postgresql_using="gin")
    op.execute("ALTER INDEX ak_chunk_embedding_idx RENAME TO rag_chunk_embedding_idx")


def downgrade() -> None:
    raise NotImplementedError("rag_chunk terugdraaien: herstel een dump van vóór deze migratie")
