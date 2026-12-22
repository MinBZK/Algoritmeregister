from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.services.rag import indexer
from app.services.rag.chunking import Chunk


class FakeClient:
    def __init__(self):
        self.batches: list[list[str]] = []

    async def embed(self, model, texts):
        self.batches.append(list(texts))
        return [[0.1] * 1536 for _ in texts]


def _fake_sessionmaker():
    class FakeSession(MagicMock):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    return lambda: FakeSession()


def _version(lars="L1"):
    org = SimpleNamespace(code="gm0363", official_name="Gemeente Amsterdam")
    return SimpleNamespace(
        name="Parkeercontrole",
        organization="Gemeente Amsterdam",
        status="In gebruik",
        category="Parkeren",
        type=None,
        description_short="Scant kentekens.",
        goal="Handhaving.",
        impact=None,
        proportionality=None,
        decision_making_process=None,
        lawful_basis=None,
        iama_description=None,
        dpia_description=None,
        algoritme=SimpleNamespace(lars=lars, organisation=org),
    )


@pytest.mark.critical
@pytest.mark.anyio
async def test_index_page_embeds_in_batches_of_64(monkeypatch):
    client = FakeClient()
    written = {}
    chunks = [Chunk("body", i, f"inhoud {i}") for i in range(150)]
    page = SimpleNamespace(id=1, path="/x", page_type="PAGE", published_revision_id=9)
    revision = SimpleNamespace(id=9, title="Titel")

    monkeypatch.setattr(indexer, "get_bigo_client", lambda: client)
    monkeypatch.setattr(indexer, "SessionLocal", _fake_sessionmaker())
    monkeypatch.setattr(indexer, "_load_published_page", lambda s, pid: (page, revision, [], []))
    monkeypatch.setattr(indexer, "build_page_chunks", lambda *a, **k: chunks)
    monkeypatch.setattr(indexer, "_write_chunks", lambda *a, **k: written.update(n=len(a[3])))

    assert await indexer.index_page(1) == 150
    assert [len(b) for b in client.batches] == [64, 64, 22]
    assert written == {"n": 150}


@pytest.mark.critical
@pytest.mark.anyio
async def test_index_publication_writes_field_chunks_and_a_card(monkeypatch):
    client = FakeClient()
    chunk_calls, entity_calls = [], []
    monkeypatch.setattr(indexer, "get_bigo_client", lambda: client)
    monkeypatch.setattr(indexer, "SessionLocal", _fake_sessionmaker())
    monkeypatch.setattr(indexer, "load_published_version", lambda s, lars: _version(lars))
    monkeypatch.setattr(indexer, "_write_chunks", lambda s, *a, **k: chunk_calls.append((a, k)))
    monkeypatch.setattr(indexer, "_write_entity", lambda s, *a, **k: entity_calls.append((a, k)))

    count = await indexer.index_publication("L1")

    assert count == 2  # description_short + goal
    (source_type, source_id, chunks, _embeddings), kwargs = chunk_calls[0]
    assert (source_type, source_id) == ("publication", "L1")
    assert kwargs["path"] == "/nl/algoritme/L1"
    assert chunks[0].context.startswith("Algoritme «Parkeercontrole» van Gemeente Amsterdam")
    (entity_type, entity_id, _card, _vector), ekw = entity_calls[0]
    assert (entity_type, entity_id) == ("publication", "L1")
    assert ekw["organisation_code"] == "gm0363" and ekw["path"] == "/nl/algoritme/L1"
    assert len(client.batches[0]) == 3  # 2 chunks + 1 card in one batch


@pytest.mark.critical
@pytest.mark.anyio
async def test_index_publication_without_published_version_removes_rows(monkeypatch):
    removed = []
    monkeypatch.setattr(indexer, "SessionLocal", _fake_sessionmaker())
    monkeypatch.setattr(indexer, "load_published_version", lambda s, lars: None)
    monkeypatch.setattr(indexer, "_remove", lambda s, t, i: removed.append((t, i)))

    assert await indexer.index_publication("L9") == 0
    assert removed == [("publication", "L9")]


@pytest.mark.critical
def test_schedule_is_a_noop_without_credentials(monkeypatch):
    tasks = MagicMock()
    monkeypatch.setattr(indexer, "Bigo", lambda: SimpleNamespace(bigo_client_id=""))
    indexer.schedule(tasks, indexer.index_publication, "L1")
    tasks.add_task.assert_not_called()

    monkeypatch.setattr(indexer, "Bigo", lambda: SimpleNamespace(bigo_client_id="id"))
    indexer.schedule(tasks, indexer.index_publication, "L1")
    tasks.add_task.assert_called_once_with(indexer.index_publication, "L1")
    indexer.schedule(None, indexer.index_publication, "L1")  # no tasks object: nothing


@pytest.mark.critical
@pytest.mark.anyio
async def test_reconcile_indexes_what_is_missing_and_removes_what_is_stale(monkeypatch):
    """Een publicatie zonder chunks of zonder kaart telt als ontbrekend; een id dat
    niet meer gepubliceerd is gaat eruit. Een mislukte job stopt de rest niet."""
    indexed, removed = [], []

    async def job(identifier):
        if identifier == "L3":
            raise RuntimeError("429")
        indexed.append(identifier)
        return 1

    def wanted(session, source):
        return {"publication": ["L1", "L2", "L3"], "ak_page": [7]}.get(source, [])

    def present(session, source):
        return {
            "publication": ({"L1", "L9"}, {"L1", "L2"}),
            "ak_page": ({"7"}, None),
        }.get(source, (set(), None if source != "organisation" else set()))

    monkeypatch.setattr(indexer, "SessionLocal", _fake_sessionmaker())
    monkeypatch.setattr(indexer, "source_ids", wanted)
    monkeypatch.setattr(indexer, "indexed_ids", present)
    monkeypatch.setattr(indexer, "_INDEX_JOBS", dict.fromkeys(indexer._INDEX_JOBS, job))
    monkeypatch.setattr(indexer, "remove_source", lambda t, i: removed.append((t, i)))

    report = await indexer.reconcile()

    assert indexed == ["L2"] and removed == [("publication", "L9")]
    assert report["publication"] == {
        "missing": 2,
        "stale": 1,
        "indexed": 1,
        "removed": 0 + 1,
        "failed": 1,
    }
    assert report["ak_page"] == {"missing": 0, "stale": 0, "indexed": 0, "removed": 0, "failed": 0}


@pytest.mark.critical
@pytest.mark.anyio
async def test_reconcile_reindexes_all_sjablonen_together(monkeypatch):
    calls = []

    async def all_sjablonen():
        calls.append("sjabloon")
        return 230

    monkeypatch.setattr(indexer, "SessionLocal", _fake_sessionmaker())
    monkeypatch.setattr(
        indexer, "source_ids", lambda s, source: ["t1", "t2"] if source == "sjabloon" else []
    )
    monkeypatch.setattr(
        indexer,
        "indexed_ids",
        lambda s, source: ({"t1"}, None) if source == "sjabloon" else (set(), None),
    )
    monkeypatch.setattr(indexer, "index_sjablonen", all_sjablonen)
    monkeypatch.setattr(indexer, "remove_source", lambda t, i: None)

    report = await indexer.reconcile()

    assert calls == ["sjabloon"] and report["sjabloon"]["indexed"] == 1
