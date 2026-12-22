import datetime
import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import VARCHAR, CheckConstraint, Computed, DateTime, Index, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.database import Base


class RagEntity(Base):
    __tablename__ = "rag_entity"
    __table_args__ = (
        CheckConstraint("entity_type IN ('publication','organisation')", name="rag_entity_type_ck"),
        UniqueConstraint("entity_type", "entity_id", name="rag_entity_identity_uc"),
        Index("rag_entity_org_idx", "entity_type", "organisation_code"),
        Index(
            "rag_entity_embedding_idx",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("rag_entity_card_tsv_gin", "card_tsv", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entity_type: Mapped[str] = mapped_column(VARCHAR(16), nullable=False)
    # Zo lang als organisation.code, die hier als id en als organisation_code staat.
    entity_id: Mapped[str] = mapped_column(VARCHAR(1024), nullable=False)
    title: Mapped[str] = mapped_column(VARCHAR(512), nullable=False)
    organisation_code: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    organisation_name: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    status: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    category: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    type: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    path: Mapped[str] = mapped_column(VARCHAR(1024), nullable=False)
    card: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(1536), nullable=False)
    card_tsv: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('NLD'::regconfig, title), 'A') || "
            "setweight(to_tsvector('NLD'::regconfig, card), 'B')",
            persisted=True,
        ),
        nullable=True,
    )
    update_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
