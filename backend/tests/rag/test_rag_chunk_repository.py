from unittest.mock import MagicMock

import pytest

from app.crud.rag_chunk import _NAMING, GLOSSARY_PATH, RagChunkRepository, glossary_anchor
from app.services.rag.chunking import Chunk, SourceChunk


@pytest.mark.critical
def test_replace_writes_source_identity_context_and_full_path():
    session = MagicMock()
    RagChunkRepository(session).replace(
        "publication",
        "L1",
        title="Parkeercontrole",
        path="/nl/algoritme/L1",
        chunks=[
            SourceChunk(Chunk("goal", 0, "Doel is …"), "Algoritme «Parkeercontrole». Veld: Doel.")
        ],
        embeddings=[[0.1] * 1536],
    )
    rows = session.add_all.call_args.args[0]
    assert (rows[0].source_type, rows[0].source_id) == ("publication", "L1")
    assert rows[0].context.startswith("Algoritme «Parkeercontrole»")
    assert rows[0].path == "/nl/algoritme/L1"
    session.execute.assert_called()  # the delete ran first


@pytest.mark.critical
def test_glossary_anchor_separates_terms_that_differ_only_in_case():
    assert glossary_anchor("Awb", 87) != glossary_anchor("AWB", 86)
    assert GLOSSARY_PATH == "/woordenlijst"


@pytest.mark.critical
def test_whole_pages_and_named_pages_read_only_the_published_revision():
    session = MagicMock()
    RagChunkRepository(session).contents_for("ak_page", ["5"])
    statement = str(session.execute.call_args.args[0])
    assert "published_revision_id" in statement and "revision_id" in statement
    assert "c.revision_id = p.published_revision_id" in _NAMING.text
