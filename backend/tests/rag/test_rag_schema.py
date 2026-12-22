import pytest
from sqlalchemy import text

from app.middleware.middleware import get_db


@pytest.mark.integration
def test_rag_chunk_is_polymorphic_and_paths_are_public():
    session = next(get_db())
    columns = {
        row[0]
        for row in session.execute(
            text("select column_name from information_schema.columns where table_name='rag_chunk'")
        )
    }
    assert {"source_type", "source_id", "context", "path", "embedding", "content_tsv"} <= columns
    assert "ak_page_id" not in columns
    bad = session.execute(
        text(
            "select count(*) from rag_chunk "
            "where path is not null and path <> '/nl' and path not like '/nl/%'"
        )
    ).scalar()
    assert bad == 0
    types = {row[0] for row in session.execute(text("select distinct source_type from rag_chunk"))}
    assert types <= {
        "ak_page",
        "ak_glossary",
        "publication",
        "organisation",
        "sjabloon",
        "ar_content",
    }


@pytest.mark.integration
def test_rag_entity_exists_with_unique_identity():
    session = next(get_db())
    constraint = session.execute(
        text(
            "select count(*) from pg_indexes where tablename='rag_entity' "
            "and indexdef like '%UNIQUE%' and indexdef like '%entity_type%entity_id%'"
        )
    ).scalar()
    assert constraint == 1


@pytest.mark.critical
def test_rag_ids_fit_every_organisation_code():
    """Een organisatie staat in de index met haar code als id; een kortere kolom liet
    het indexeren van die organisatie en haar algoritmes mislukken."""
    from sqlalchemy import VARCHAR

    from app import models

    code = models.Organisation.__table__.c.code.type
    assert isinstance(code, VARCHAR) and code.length is not None
    for column in (
        models.RagChunk.__table__.c.source_id,
        models.RagEntity.__table__.c.entity_id,
        models.RagEntity.__table__.c.organisation_code,
    ):
        assert isinstance(column.type, VARCHAR), column
        assert (column.type.length or 0) >= code.length, column
