from unittest.mock import MagicMock

import pytest

from etl import cron_job
from etl.jobs import index_rag


@pytest.mark.critical
def test_bootstrap_indexes_only_sources_that_are_empty(monkeypatch):
    calls = []

    async def fake_job(name):
        calls.append(name)
        return 1

    monkeypatch.setattr(index_rag, "_rebuild_source", fake_job)
    monkeypatch.setattr(index_rag, "_rebuild_vector_index", lambda: None)
    repo = MagicMock()
    repo.has_any.side_effect = lambda t: t in ("ak_page", "ak_glossary")
    monkeypatch.setattr(index_rag, "RagChunkRepository", lambda s: repo)
    monkeypatch.setattr(index_rag, "SessionLocal", lambda: MagicMock())

    result = index_rag.main(index_all=False)

    assert set(calls) == {"publication", "organisation", "sjabloon", "ar_content"}
    assert result == dict.fromkeys(calls, 1)


@pytest.mark.critical
def test_all_rebuilds_every_source(monkeypatch):
    calls = []

    async def fake_job(name):
        calls.append(name)
        return 0

    monkeypatch.setattr(index_rag, "_rebuild_source", fake_job)
    monkeypatch.setattr(index_rag, "_rebuild_vector_index", lambda: None)
    index_rag.main(index_all=True)
    assert calls == list(index_rag.SOURCES)


@pytest.mark.critical
def test_a_rebuild_ends_with_a_fresh_vector_index_and_an_empty_run_does_not(monkeypatch):
    reindexed = []

    async def fake_job(name):
        return 1

    monkeypatch.setattr(index_rag, "_rebuild_source", fake_job)
    monkeypatch.setattr(index_rag, "_rebuild_vector_index", lambda: reindexed.append(True))
    index_rag.main(source="ak_page")
    assert reindexed == [True]

    monkeypatch.setattr(index_rag, "_empty_sources", lambda: [])
    index_rag.main(index_all=False)
    assert reindexed == [True]


@pytest.mark.critical
def test_nightly_cron_reconciles_but_never_rebuilds():
    import inspect

    source = inspect.getsource(cron_job)
    assert "reconcile_rag" in source
    assert "index_rag" not in source
    assert "index_ak_chunks" not in source


@pytest.mark.critical
def test_reconcile_job_needs_the_gateway_credential(monkeypatch):
    from types import SimpleNamespace

    from etl.jobs import reconcile_rag

    monkeypatch.setattr(reconcile_rag, "Bigo", lambda: SimpleNamespace(bigo_client_id=""))
    monkeypatch.setattr(reconcile_rag.indexer, "reconcile", None)

    assert reconcile_rag.main() == {}
