"""The response cache must not be able to grow without bound.

The guarantee is structural, not a cap: no cached endpoint accepts free-form
input, so the set of cache keys is finite and small. Every ``@cache``-decorated
endpoint takes a ``Session`` (which the key builder drops) and at most a
``Language``, which has one member -- so the whole cache is one entry per
cached endpoint.

This is what the original bug violated. ``/api/static-content`` cached per
``groups``/``exclude_groups`` combination, both free-form strings, so an
unknown value returned the full 112 kB tree and cached it under a fresh key:
+115 kB of RSS per request, dead linear, no ceiling, on an endpoint with no
rate limit in front of it. It is no longer cached at all.
"""

import ast
import asyncio
from pathlib import Path

import pytest
from fastapi_cache import FastAPICache

from app.main import startup
from app.schemas.misc import Language

ROUTERS = Path("app/routers")

# Annotations a cached endpoint may declare. Each is finite: a Session is
# dropped from the key by the key builder, and Language is an enum.
BOUNDED_ANNOTATIONS = {
    "Annotated[Session, Depends(get_db)]",
    "Annotated[Language, Path()]",
}

# Above the real ceiling, but low enough that a genuine blow-up trips it.
MAX_REACHABLE_KEYS = 100


def cached_endpoints() -> list[tuple[str, str, list[str]]]:
    """Every ``@cache``-decorated function under app/routers, by source.

    Deliberately AST over the source rather than walking ``app.routes``:
    FastAPI keeps included routers in a private wrapper type that changes
    between versions, and a guard that silently finds nothing is worse than no
    guard -- which is exactly what happened when this was first written
    against the route table.
    """
    found = []
    for path in sorted(ROUTERS.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            decorators = {
                ast.unparse(d.func if isinstance(d, ast.Call) else d) for d in node.decorator_list
            }
            if "cache" not in decorators:
                continue
            annotations = [
                ast.unparse(a.annotation) if a.annotation else "<none>" for a in node.args.args
            ]
            found.append((str(path), node.name, annotations))
    return found


@pytest.mark.critical
def test_the_guard_actually_finds_the_cached_endpoints():
    """If the scan silently returns nothing, the tests below pass vacuously."""
    assert len(cached_endpoints()) > 10


@pytest.mark.critical
def test_no_cached_endpoint_accepts_free_form_input():
    offenders = [
        (path, name, annotation)
        for path, name, annotations in cached_endpoints()
        for annotation in annotations
        if annotation not in BOUNDED_ANNOTATIONS
    ]
    assert offenders == [], (
        "a cached endpoint takes a parameter whose values are not finite, so its "
        "cache keys are not either. Either do not cache it, or constrain the "
        f"parameter to an enum: {offenders}"
    )


@pytest.mark.critical
def test_the_whole_cache_cannot_exceed_a_handful_of_entries():
    """The number this pins is the point: the cache has a ceiling you can
    count, which is why it needs no eviction policy.
    """
    reachable = len(cached_endpoints()) * len(Language)

    assert reachable <= MAX_REACHABLE_KEYS, (
        f"{reachable} reachable cache keys; the cache was sized on the "
        "assumption that this stays small"
    )


@pytest.mark.critical
def test_static_content_is_not_among_them():
    """Named explicitly: it is the endpoint every server-rendered page hits,
    and the one whose caching caused the unbounded growth.
    """
    assert not [name for path, name, _ in cached_endpoints() if "static_content" in path]


@pytest.mark.critical
def test_the_key_builder_produces_keys_clear_can_match():
    """Regression: keys used to be built as ``": :dashboard: <hash>"`` while
    ``FastAPICache.clear`` matches ``startswith(":dashboard")``, so every
    ``clear(namespace=...)`` silently removed nothing -- which made
    ``cache_clearing()``'s midnight dashboard clear a no-op.
    """
    FastAPICache.reset()
    asyncio.run(startup())
    try:
        key = FastAPICache.get_key_builder()(
            test_the_key_builder_produces_keys_clear_can_match,
            ":dashboard",
            args=(),
            kwargs={},
        )
        assert isinstance(key, str), "the app's key builder is sync"
        assert key.startswith(":dashboard")
    finally:
        FastAPICache.reset()
