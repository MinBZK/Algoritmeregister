"""ak_chunk

Chunk store for the Algoritmekader RAG chatbot. See the internal design notes.

The GIN index is an expression index on to_tsvector('NLD'::regconfig, content).
'NLD' is the tuned configuration (hunspell + synonyms + abbreviations) already
used elsewhere in this schema, not Postgres' stock 'dutch'. The two-argument
form of to_tsvector is IMMUTABLE, which is what makes the index legal; the
retrieval query must repeat this expression character for character or Postgres
will not use it.

The two unique indexes are partial because NULL <> NULL in SQL: a chunk carries
either ak_page_id or glossary_term_id, never both, so a single composite UNIQUE
over both nullable columns would constrain nothing.

Revision ID: b1c2d3e4f5a6
Revises: c9d0e1f2a3b4
Create Date: 2026-08-28 14:00:00.000000

"""

import pgvector.sqlalchemy
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "b1c2d3e4f5a6"
down_revision = "e1f2a3b4c5d6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ak_chunk",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ak_page_id", sa.Integer(), nullable=True),
        sa.Column("glossary_term_id", sa.Integer(), nullable=True),
        sa.Column("revision_id", sa.Integer(), nullable=True),
        sa.Column("source_type", sa.VARCHAR(length=16), nullable=False),
        sa.Column("title", sa.VARCHAR(length=512), nullable=False),
        sa.Column("path", sa.VARCHAR(length=1024), nullable=True),
        sa.Column("page_type", sa.VARCHAR(length=16), nullable=True),
        sa.Column("field", sa.VARCHAR(length=32), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.Vector(1536), nullable=False),
        sa.Column(
            "create_dt",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(ak_page_id IS NOT NULL) <> (glossary_term_id IS NOT NULL)",
            name="ak_chunk_one_source_ck",
        ),
        sa.ForeignKeyConstraint(["ak_page_id"], ["ak_page.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(["glossary_term_id"], ["ak_glossary_term.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(["revision_id"], ["ak_page_revision.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ak_chunk_ak_page_id"), "ak_chunk", ["ak_page_id"])
    op.create_index(op.f("ix_ak_chunk_glossary_term_id"), "ak_chunk", ["glossary_term_id"])
    op.create_index(
        "ak_chunk_page_field_index_uc",
        "ak_chunk",
        ["ak_page_id", "field", "chunk_index"],
        unique=True,
        postgresql_where=sa.text("ak_page_id IS NOT NULL"),
    )
    op.create_index(
        "ak_chunk_glossary_index_uc",
        "ak_chunk",
        ["glossary_term_id", "chunk_index"],
        unique=True,
        postgresql_where=sa.text("glossary_term_id IS NOT NULL"),
    )
    op.create_index(
        "ak_chunk_embedding_idx",
        "ak_chunk",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.execute(
        "CREATE INDEX ak_chunk_content_tsv_idx ON ak_chunk "
        "USING gin (to_tsvector('NLD'::regconfig, content));"
    )


def downgrade() -> None:
    op.drop_index("ak_chunk_content_tsv_idx", table_name="ak_chunk")
    op.drop_index("ak_chunk_embedding_idx", table_name="ak_chunk")
    op.drop_index("ak_chunk_glossary_index_uc", table_name="ak_chunk")
    op.drop_index("ak_chunk_page_field_index_uc", table_name="ak_chunk")
    op.drop_index(op.f("ix_ak_chunk_glossary_term_id"), table_name="ak_chunk")
    op.drop_index(op.f("ix_ak_chunk_ak_page_id"), table_name="ak_chunk")
    op.drop_table("ak_chunk")
