"""Spans worden achteraf met hun echte tijden gemaakt, niet tijdens de beurt: een
span die open staat in een async generator die yieldt, verliest zijn context."""

import functools
import json
import time
from contextlib import contextmanager
from dataclasses import asdict

from asgi_correlation_id import correlation_id

from app.core.settings import Bigo, Rag
from app.services.rag.fusion import ChunkHit, source_key
from app.services.rag.planner import Plan, planner_messages
from app.utils.logger import get_logger

logger = get_logger(__name__)

_SPAN_KIND = "openinference.span.kind"
_INPUT_VALUE = "input.value"
_OUTPUT_VALUE = "output.value"


@functools.cache
def _tracer(url: str):
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    resource = Resource.create({"service.name": "ida", "openinference.project.name": "ida"})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=url)))
    return provider.get_tracer("ida")


def _documents(hits: list[ChunkHit], markers: dict[str, int]) -> dict:
    attributes: dict = {}
    for i, hit in enumerate(hits):
        prefix = f"retrieval.documents.{i}.document"
        metadata = {
            "title": hit.title,
            "source_type": hit.source_type,
            "field": hit.field,
            "chunk": hit.chunk_index,
            "page_type": hit.page_type,
            "organisation": hit.organisation,
            "marker": markers.get(source_key(hit)),
        }
        attributes[f"{prefix}.id"] = hit.path or f"{hit.source_type}/{hit.source_id}"
        attributes[f"{prefix}.content"] = hit.content
        if hit.distance is not None:
            attributes[f"{prefix}.score"] = hit.distance
        attributes[f"{prefix}.metadata"] = json.dumps(metadata, ensure_ascii=False)
    return attributes


def _messages(messages: list[dict], direction: str = "input") -> dict:
    return {
        f"llm.{direction}_messages.{i}.message.{key}": message[key]
        for i, message in enumerate(messages)
        for key in ("role", "content")
    }


def _usage(usage: dict | None) -> dict:
    if not usage:
        return {}
    counts = {
        "llm.token_count.prompt": usage.get("prompt_tokens"),
        "llm.token_count.completion": usage.get("completion_tokens"),
        "llm.token_count.total": usage.get("total_tokens"),
    }
    extra = {"cost": usage.get("cost"), "performance": usage.get("performance")}
    return {
        **{key: value for key, value in counts.items() if value is not None},
        "metadata": json.dumps(extra, ensure_ascii=False),
    }


def _to_ns(*marks: float) -> list[int]:
    offset = time.time_ns() - time.perf_counter_ns()
    return [offset + int(mark * 1e9) for mark in marks]


def _metadata(status: dict) -> str:
    return json.dumps({**status, "correlation_id": correlation_id.get()}, ensure_ascii=False)


@contextmanager
def _sending():
    try:
        yield
    except Exception:
        logger.warning("RAG-trace niet verstuurd", exc_info=True)


def trace_turn(
    *,
    message: str,
    history: list[dict],
    plan: Plan,
    hits: list[ChunkHit],
    markers: dict[str, int],
    status: dict,
    answer: str,
    llm_messages: list[dict] | None,
    usage: dict | None,
    marks: tuple[float, float, float, float],
) -> None:
    """`marks` zijn perf_counter-tijden: begin, plan klaar, routing klaar, antwoord klaar."""
    url = Rag().rag_trace_url
    if not url:
        return
    with _sending():
        from opentelemetry import trace
        from opentelemetry.trace import Status, StatusCode

        tracer = _tracer(url)
        started, planned, routed, streamed = _to_ns(*marks)
        root = tracer.start_span(
            "beurt",
            start_time=started,
            attributes={
                _SPAN_KIND: "CHAIN",
                _INPUT_VALUE: message,
                _OUTPUT_VALUE: answer,
                "metadata": _metadata(status),
            },
        )
        parent = trace.set_span_in_context(root)
        parsed = {key: value for key, value in asdict(plan).items() if key != "raw"}
        planner = {
            _SPAN_KIND: "LLM",
            "llm.model_name": Bigo().llm_model,
            _INPUT_VALUE: message,
            _OUTPUT_VALUE: json.dumps(parsed, ensure_ascii=False),
            "output.mime_type": "application/json",
            "metadata": json.dumps({"source": plan.source}),
            **_messages(planner_messages(message, history)),
        }
        if plan.raw is not None:
            planner |= _messages([{"role": "assistant", "content": plan.raw}], "output")
        children = [
            ("planner", started, planned, planner),
            (
                f"retrieval {status.get('intent')}/{status.get('variant')}",
                planned,
                routed,
                {
                    _SPAN_KIND: "RETRIEVER",
                    _INPUT_VALUE: plan.standalone_query,
                    **_documents(hits, markers),
                },
            ),
        ]
        if llm_messages is not None:
            children.append(
                (
                    "antwoord",
                    routed,
                    streamed,
                    {
                        _SPAN_KIND: "LLM",
                        "llm.model_name": status.get("model", ""),
                        _INPUT_VALUE: message,
                        _OUTPUT_VALUE: answer,
                        **_messages(llm_messages),
                        **_messages([{"role": "assistant", "content": answer}], "output"),
                        **_usage(usage),
                    },
                )
            )
        for name, start, end, attributes in children:
            tracer.start_span(name, context=parent, start_time=start, attributes=attributes).end(
                end_time=end
            )
        root.set_status(Status(StatusCode.OK))
        root.end()


def trace_failure(
    *, message: str, status: dict, shown: str, error: Exception, started: float
) -> None:
    url = Rag().rag_trace_url
    if not url:
        return
    with _sending():
        from opentelemetry.trace import Status, StatusCode

        span = _tracer(url).start_span(
            "beurt",
            start_time=_to_ns(started)[0],
            attributes={
                _SPAN_KIND: "CHAIN",
                _INPUT_VALUE: message,
                _OUTPUT_VALUE: shown,
                "metadata": _metadata(status),
            },
        )
        span.record_exception(error)
        span.set_status(Status(StatusCode.ERROR, f"{type(error).__name__}: {error}"))
        span.end()
