from sqlalchemy import delete, exists, select, text
from sqlalchemy.orm import Session

from app import models
from app.services.rag.fusion import EntityHit, entity_key, rrf_rank

_COLUMNS = """
    SELECT e.entity_type, e.entity_id, e.title, e.path, e.card, e.organisation_code,
           e.organisation_name, e.status, e.category,
           (e.embedding <=> CAST(:query_embedding AS vector)) AS distance
    FROM rag_entity e
"""
_FILTERS = """
    WHERE (:entity_type IS NULL OR e.entity_type = :entity_type)
      AND (:organisation_code IS NULL OR e.organisation_code = :organisation_code)
"""
_VECTOR_SQL = text(
    _COLUMNS + _FILTERS + " ORDER BY e.embedding <=> CAST(:query_embedding AS vector) LIMIT :limit"
)
_TEXT_SQL = text(
    "WITH q AS (SELECT replace(plainto_tsquery('NLD'::regconfig, :query)::text, '&', '|')::tsquery AS or_query) "
    + _COLUMNS
    + " CROSS JOIN q"
    + _FILTERS
    + " AND e.card_tsv @@ q.or_query ORDER BY ts_rank_cd(e.card_tsv, q.or_query) DESC LIMIT :limit"
)


def _vector_literal(vector: list[float]) -> str:
    return "[" + ", ".join(str(value) for value in vector) + "]"


def _to_hit(row) -> EntityHit:
    return EntityHit(
        entity_type=row.entity_type,
        entity_id=row.entity_id,
        title=row.title,
        path=row.path,
        card=row.card,
        organisation_code=row.organisation_code,
        organisation_name=row.organisation_name,
        status=row.status,
        category=row.category,
        distance=row.distance,
    )


class RagEntityRepository:
    def __init__(self, session: Session):
        self.session = session

    def replace(
        self,
        entity_type: str,
        entity_id: str,
        *,
        title: str,
        path: str,
        card: str,
        embedding: list[float],
        organisation_code: str | None = None,
        organisation_name: str | None = None,
        status: str | None = None,
        category: str | None = None,
        type_: str | None = None,
    ) -> None:
        self.delete(entity_type, entity_id)
        self.session.add(
            models.RagEntity(
                entity_type=entity_type,
                entity_id=entity_id,
                title=title,
                path=path,
                card=card,
                embedding=embedding,
                organisation_code=organisation_code,
                organisation_name=organisation_name,
                status=status,
                category=category,
                type=type_,
            )
        )
        self.session.flush()

    def delete(self, entity_type: str, entity_id: str) -> int:
        result = self.session.execute(
            delete(models.RagEntity).where(
                models.RagEntity.entity_type == entity_type,
                models.RagEntity.entity_id == entity_id,
            )
        )
        return result.rowcount or 0  # ty:ignore[unresolved-attribute]

    def get(self, entity_type: str, entity_id: str) -> EntityHit | None:
        row = self.session.execute(
            text(
                _COLUMNS.replace("(e.embedding <=> CAST(:query_embedding AS vector))", "NULL")
                + " WHERE e.entity_type = :entity_type AND e.entity_id = :entity_id"
            ),
            {"entity_type": entity_type, "entity_id": entity_id},
        ).first()
        return _to_hit(row) if row else None

    def search(
        self,
        query_vector: list[float],
        query_text: str,
        *,
        entity_type: str | None = None,
        organisation_code: str | None = None,
        limit: int = 5,
    ) -> list[EntityHit]:
        params = {
            "query_embedding": _vector_literal(query_vector),
            "entity_type": entity_type,
            "organisation_code": organisation_code,
            "limit": limit * 3,
        }
        by_vector = [_to_hit(r) for r in self.session.execute(_VECTOR_SQL, params).fetchall()]
        by_text = [
            _to_hit(r)
            for r in self.session.execute(_TEXT_SQL, {**params, "query": query_text}).fetchall()
        ]
        return rrf_rank([by_vector, by_text], key=entity_key)[:limit]

    def publications_of(self, organisation_code: str, limit: int = 5) -> list[EntityHit]:
        rows = self.session.execute(
            select(models.RagEntity)
            .where(
                models.RagEntity.entity_type == "publication",
                models.RagEntity.organisation_code == organisation_code,
            )
            .order_by(models.RagEntity.update_dt.desc())
            .limit(limit)
        ).scalars()
        return [
            EntityHit(
                entity_type=e.entity_type,
                entity_id=e.entity_id,
                title=e.title,
                path=e.path,
                card=e.card,
                organisation_code=e.organisation_code,
                organisation_name=e.organisation_name,
                status=e.status,
                category=e.category,
            )
            for e in rows
        ]

    def has_any(self, entity_type: str) -> bool:
        return bool(
            self.session.scalar(select(exists().where(models.RagEntity.entity_type == entity_type)))
        )
