"""The c3po field validator must reuse one pooled HTTP client.

It used to call ``httpx.Client().post(...)`` inline: a fresh client, and so a
fresh connection pool, for every validated field. The validator is attached to
*every* string field of AlgorithmIn (``_get_algorithm_in_validators``), so
saving one algorithm paid a TCP + TLS handshake per field instead of reusing a
single connection.

Measured first, to be accurate about what this is and is not: an abandoned
``httpx.Client`` is NOT a memory leak. 400 unclosed clients that each made a
request grew RSS by 28 MB once and then stayed flat, and file descriptors never
grew -- httpx tears the pool down when the client is collected. This is a
latency and connection-churn fix, not a memory one.
"""

import httpx
import pytest
from pydantic import create_model, field_validator

from app.schemas import versions

FIELDS = [f"field_{i}" for i in range(25)]


def _model_with_c3po_validator():
    """A model shaped like AlgorithmIn: the validator on every string field."""
    # ty cannot type create_model's **kwargs form; the production builders in
    # app/schemas/versions.py use the same call shape.
    return create_model(  # ty:ignore[no-matching-overload]
        "ModelUnderTest",
        **dict.fromkeys(FIELDS, (str, ...)),
        __validators__={"c3po": field_validator(*FIELDS)(versions.apply_c3po_rules)},
    )


@pytest.fixture(autouse=True)
def _fresh_client():
    versions.get_c3po_client.cache_clear()
    yield
    versions.get_c3po_client.cache_clear()


@pytest.mark.critical
def test_the_client_is_created_once_and_reused():
    first = versions.get_c3po_client()
    assert isinstance(first, httpx.Client)
    assert versions.get_c3po_client() is first


@pytest.mark.critical
def test_one_save_builds_one_client_not_one_per_field(monkeypatch):
    """The regression guard: 25 validated fields, 1 connection pool."""
    built = []

    class CountingClient(httpx.Client):
        def __init__(self, *args, **kwargs):
            built.append(1)
            super().__init__(*args, **kwargs)

        def post(self, *_args, **_kwargs):  # never reach the network
            raise httpx.ConnectError("no c3po in tests")

    monkeypatch.setattr(versions.httpx, "Client", CountingClient)

    _model_with_c3po_validator()(**dict.fromkeys(FIELDS, "some text"))

    assert len(built) == 1, f"built {len(built)} clients for {len(FIELDS)} validated fields"


@pytest.mark.critical
def test_a_connection_error_leaves_the_shared_client_usable(monkeypatch):
    """A failed c3po call must not reject the save, and the shared client has
    to stay usable for the next field -- the old code got a brand new client
    every time, so this is the behaviour the change has to preserve.
    """
    calls = []

    def boom(*_args, **_kwargs):
        calls.append(1)
        raise httpx.ConnectError("c3po down")

    monkeypatch.setattr(versions.get_c3po_client(), "post", boom)

    instance = _model_with_c3po_validator()(**dict.fromkeys(FIELDS, "some text"))

    assert len(calls) == len(FIELDS), "every field still got validated"
    assert instance.field_0 == "some text", "a c3po outage must not reject the save"
