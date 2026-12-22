from sqlalchemy import String, case, cast, delete, exists, select, text
from sqlalchemy.orm import Session

from app import models
from app.services.rag.chunking import SourceChunk
from app.utils.slug import slugify

# The stable address of the woordenlijst. The site forwards it to whichever
# published page holds the ak-glossary-block (one anchor per term), so an
# editor can move or rename that page without breaking a stored citation.
# Relative to _PUBLIC_PREFIX ("/nl/algoritmekader" in app/services/rag/chat.py),
# same as AkPage.path -- no leading /algoritmekader, or the built URL doubles it up.
GLOSSARY_PATH = "/woordenlijst"


def glossary_anchor(term: str, term_id: int) -> str:
    """Anchor for one woordenlijst entry, used by the page and by the citation
    URL that points at it.

    The id is what makes it unique: slugify() folds case, so 'Awb' and 'AWB' --
    two separate rows with the same definition -- would otherwise share an
    anchor. Then sources_markdown(), which dedupes on url, drops the second
    while the model's [n] still points at it.
    """
    return f"{slugify(term)}-{term_id}"


_NAMING = text(
    """
    SELECT c.source_type, c.source_id, c.title, c.path, c.page_type, c.field,
           c.chunk_index, c.content, NULL AS organisation
    FROM rag_chunk c
    LEFT JOIN ak_page p ON c.source_type = 'ak_page' AND p.id::text = c.source_id
    WHERE c.source_type IN ('ak_page', 'ar_content')
      AND (
          c.source_type <> 'ak_page'
          OR (p.published_revision_id IS NOT NULL AND c.revision_id = p.published_revision_id)
      )
      AND word_similarity(:name, lower(c.content)) >= :min_score
    ORDER BY word_similarity(:name, lower(c.content)) DESC, c.source_id, c.chunk_index
    LIMIT :limit
    """
)


class RagChunkRepository:
    def __init__(self, session: Session):
        self.session = session

    def delete_for(self, source_type: str, source_id: str) -> int:
        result = self.session.execute(
            delete(models.RagChunk).where(
                models.RagChunk.source_type == source_type,
                models.RagChunk.source_id == source_id,
            )
        )
        return result.rowcount or 0  # ty:ignore[unresolved-attribute]

    def replace(
        self,
        source_type: str,
        source_id: str,
        *,
        title: str,
        path: str | None,
        chunks: list[SourceChunk],
        embeddings: list[list[float]],
        page_type: str | None = None,
        revision_id: int | None = None,
    ) -> None:
        self.delete_for(source_type, source_id)
        self.session.add_all(
            [
                models.RagChunk(
                    source_type=source_type,
                    source_id=source_id,
                    revision_id=revision_id,
                    title=title,
                    path=path,
                    page_type=page_type,
                    field=item.chunk.field,
                    chunk_index=item.chunk.chunk_index,
                    context=item.context,
                    content=item.chunk.content,
                    embedding=embedding,
                )
                for item, embedding in zip(chunks, embeddings, strict=True)
            ]
        )

    def contents_for(
        self, source_type: str, source_ids: list[str]
    ) -> list[tuple[str, str, int, str]]:
        chunk = models.RagChunk
        field_order = case(
            (chunk.field == "summary", 0), (chunk.field == "toelichting", 1), else_=2
        )
        page = models.AkPage
        stmt = (
            select(chunk.source_id, chunk.field, chunk.chunk_index, chunk.content)
            .join(page, cast(page.id, String) == chunk.source_id)
            .where(
                chunk.source_type == source_type,
                chunk.source_id.in_(source_ids),
                page.published_revision_id.isnot(None),
                chunk.revision_id == page.published_revision_id,
            )
            .order_by(chunk.source_id, field_order, chunk.chunk_index)
        )
        return [tuple(row) for row in self.session.execute(stmt).all()]

    def naming(self, name: str, min_score: float, limit: int) -> list:
        return list(
            self.session.execute(
                _NAMING, {"name": name.casefold(), "min_score": min_score, "limit": limit}
            ).all()
        )

    def has_any(self, source_type: str) -> bool:
        stmt = select(exists().where(models.RagChunk.source_type == source_type))
        return bool(self.session.scalar(stmt))
