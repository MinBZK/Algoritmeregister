import json
import time

import httpx
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from app.services.rag import tracing
from app.services.rag.fusion import ChunkHit
from app.services.rag.planner import Plan


def _exporter(monkeypatch) -> InMemorySpanExporter:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setenv("RAG_TRACE_URL", "http://localhost:6006/v1/traces")
    monkeypatch.setattr(tracing, "_tracer", lambda url: provider.get_tracer("test"))
    return exporter


def test_a_turn_becomes_a_trace_with_what_retrieval_found(monkeypatch):
    exporter = _exporter(monkeypatch)
    hit = ChunkHit(
        source_type="ak_page",
        source_id="12",
        title="Impactanalyse",
        path="/nl/algoritmekader/impactanalyse",
        page_type="onderwerp",
        field="body",
        chunk_index=0,
        content="Een IAMA is een impacttoets.",
        distance=0.22,
    )
    plan = Plan(
        "general", (), None, "Moet een impactvol algoritme een IAMA?", raw='{"intent": "general"}'
    )
    now = time.perf_counter()

    tracing.trace_turn(
        message="Moet een impactvol algoritme een IAMA?",
        history=[{"role": "user", "content": "Hoi"}],
        plan=plan,
        hits=[hit],
        markers={"ak_page:12": 1},
        status={"intent": "general", "variant": "default", "model": "gemma"},
        answer="Ja [1].",
        llm_messages=[{"role": "system", "content": "BRONNEN:\n[1] Impactanalyse"}],
        usage={"prompt_tokens": 9000, "completion_tokens": 120, "total_tokens": 9120},
        marks=(now, now + 0.1, now + 0.2, now + 0.3),
    )

    spans = {span.name: span for span in exporter.get_finished_spans()}
    assert set(spans) == {"beurt", "planner", "retrieval general/default", "antwoord"}
    attributes = {name: dict(span.attributes or {}) for name, span in spans.items()}
    retrieval = attributes["retrieval general/default"]
    assert retrieval["retrieval.documents.0.document.id"] == "/nl/algoritmekader/impactanalyse"
    assert json.loads(str(retrieval["retrieval.documents.0.document.metadata"]))["marker"] == 1
    planner = attributes["planner"]
    assert planner["llm.output_messages.0.message.content"] == '{"intent": "general"}'
    assert planner["llm.input_messages.1.message.content"] == "Hoi"
    answer = attributes["antwoord"]
    assert str(answer["llm.input_messages.0.message.content"]).startswith("BRONNEN")
    assert answer["llm.token_count.prompt"] == 9000
    assert spans["planner"].parent == spans["beurt"].context
    assert spans["beurt"].status.status_code == StatusCode.OK


def test_a_failed_turn_is_traced_as_an_error(monkeypatch):
    exporter = _exporter(monkeypatch)
    error = httpx.ConnectError("gateway weg")

    tracing.trace_failure(
        message="Wat is een IAMA?",
        status={"outcome": "unavailable", "error": None},
        shown="De assistent is nu niet bereikbaar.",
        error=error,
        started=time.perf_counter(),
    )

    (span,) = exporter.get_finished_spans()
    assert span.status.status_code == StatusCode.ERROR
    assert dict(span.attributes or {})["input.value"] == "Wat is een IAMA?"
    assert span.events[0].name == "exception"


def test_without_a_trace_url_nothing_is_traced(monkeypatch):
    monkeypatch.setenv("RAG_TRACE_URL", "")
    called = []
    monkeypatch.setattr(tracing, "_tracer", called.append)
    tracing.trace_turn(
        message="Hoi",
        history=[],
        plan=Plan("chitchat", (), None, "Hoi"),
        hits=[],
        markers={},
        status={},
        answer="Hallo!",
        llm_messages=None,
        usage=None,
        marks=(0.0, 0.0, 0.0, 0.0),
    )
    assert called == []
