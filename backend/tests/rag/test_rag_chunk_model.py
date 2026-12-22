from typing import cast

import pytest
from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, Table, UniqueConstraint

from app import models

# Base.__table__ is typed as the more abstract FromClause, which doesn't know
# about .name/.constraints/.indexes -- those are real Table attributes, just
# not ones the declarative base's stub exposes.
_table = cast(Table, models.RagChunk.__table__)


@pytest.mark.critical
def test_chunk_table_shape():
    table = _table

    assert table.name == "rag_chunk"
    assert cast(Vector, table.c.embedding.type).dim == 1536
    assert {c.name for c in table.c} >= {
        "id",
        "source_type",
        "source_id",
        "revision_id",
        "title",
        "path",
        "page_type",
        "field",
        "chunk_index",
        "context",
        "content",
        "embedding",
        "content_tsv",
        "create_dt",
    }


@pytest.mark.critical
def test_source_type_is_constrained_to_known_kinds():
    checks = [c for c in _table.constraints if isinstance(c, CheckConstraint)]
    assert any("source_type" in str(c.sqltext) and "ak_page" in str(c.sqltext) for c in checks)


@pytest.mark.critical
def test_a_chunk_is_unique_per_source_field_and_index():
    uniques = [c for c in _table.constraints if isinstance(c, UniqueConstraint)]
    assert any(
        {col.name for col in c.columns} == {"source_type", "source_id", "field", "chunk_index"}
        for c in uniques
    )


def test_the_generated_tsvector_is_never_written_by_the_orm():
    """Een INSERT die content_tsv meestuurt, ook als NULL, wordt door Postgres
    geweigerd: de kolom is GENERATED ALWAYS. Zo brak het herindexeren na een
    wijziging in het CMS."""
    from sqlalchemy import insert
    from sqlalchemy.dialects import postgresql

    statement = insert(models.RagChunk).values(
        source_type="ak_page",
        source_id="1",
        title="t",
        field="body",
        chunk_index=0,
        content="c",
        embedding=[0.0],
    )
    compiled = str(statement.compile(dialect=postgresql.dialect()))
    assert "content_tsv" not in compiled
    assert models.RagChunk.__table__.c.content_tsv.computed is not None
