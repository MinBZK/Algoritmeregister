import datetime
import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    VARCHAR,
    CheckConstraint,
    Computed,
    DateTime,
    Index,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.database import Base


class RagChunk(Base):
    __tablename__ = "rag_chunk"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('ak_page','ak_glossary','publication','organisation',"
            "'sjabloon','ar_content')",
            name="rag_chunk_source_type_ck",
        ),
        UniqueConstraint(
            "source_type",
            "source_id",
            "field",
            "chunk_index",
            name="rag_chunk_source_field_index_uc",
        ),
        Index(
            "rag_chunk_embedding_idx",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("rag_chunk_content_tsv_gin", "content_tsv", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_type: Mapped[str] = mapped_column(VARCHAR(16), nullable=False, index=True)
    # Zo lang als organisation.code: een organisatie is een bron met haar code als id.
    source_id: Mapped[str] = mapped_column(VARCHAR(1024), nullable=False)
    revision_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(VARCHAR(512), nullable=False)
    path: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    page_type: Mapped[str | None] = mapped_column(VARCHAR(16), nullable=True)
    field: Mapped[str] = mapped_column(VARCHAR(32), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    context: Mapped[str] = mapped_column(Text, nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(1536), nullable=False)
    content_tsv: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('NLD'::regconfig, coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('NLD'::regconfig, context), 'B') || "
            "setweight(to_tsvector('NLD'::regconfig, content), 'B')",
            persisted=True,
        ),
        nullable=True,
    )
    create_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
