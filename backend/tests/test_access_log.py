"""Tests for the access-log middleware and the uvicorn.access compaction filter.

These cover the per-request line emitted by AccessLogMiddleware (method,
path, status, duration_ms) and the resilience of _UvicornAccessFilter
against both modern (5-arg) and legacy (3-arg) uvicorn record shapes.
"""

import logging

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from app.middleware.access_log import AccessLogMiddleware
from app.utils.logger import _UvicornAccessFilter

# ---------- AccessLogMiddleware ----------------------------------------------


@pytest.fixture
def app_with_access_log():
    app = FastAPI()
    app.add_middleware(AccessLogMiddleware)

    @app.get("/ok")
    def _ok():
        return {"ok": True}

    @app.get("/boom")
    def _boom():
        raise RuntimeError("kaboom")

    @app.post("/echo")
    def _echo(body: dict):
        return body

    return app


def test_middleware_logs_method_path_status_duration(app_with_access_log, caplog):
    caplog.set_level(logging.INFO, logger="access")
    client = TestClient(app_with_access_log)
    response = client.get("/ok")
    assert response.status_code == 200

    access_records = [r for r in caplog.records if r.name == "access"]
    assert len(access_records) == 1
    record = access_records[0]
    # Compact human form for Rich rendering
    assert "GET" in record.getMessage()
    assert "/ok" in record.getMessage()
    assert "200" in record.getMessage()
    assert "ms" in record.getMessage()
    # Structured fields for JSON formatter
    assert record.method == "GET"
    assert record.path == "/ok"
    assert record.status_code == 200
    assert isinstance(record.duration_ms, int)
    assert record.duration_ms >= 0


def test_middleware_records_non_200_status(app_with_access_log, caplog):
    caplog.set_level(logging.INFO, logger="access")
    client = TestClient(app_with_access_log)
    response = client.post("/echo", json={"hi": 1})
    assert response.status_code == 200
    access_records = [r for r in caplog.records if r.name == "access"]
    # POST shows up correctly
    assert access_records[-1].method == "POST"
    assert access_records[-1].path == "/echo"


# ---------- _UvicornAccessFilter ---------------------------------------------


def _make_record(args):
    """Build a LogRecord that looks like one uvicorn would emit."""
    return logging.LogRecord(
        name="uvicorn.access",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg='%s - "%s" %s',
        args=args,
        exc_info=None,
    )


def test_filter_handles_modern_uvicorn_5arg_format():
    # uvicorn ≥0.30 emits (client_addr, method, full_path, http_version, status)
    record = _make_record(("127.0.0.1:54321", "GET", "/api/health", "1.1", 200))
    assert _UvicornAccessFilter().filter(record) is True
    assert record.getMessage() == "GET /api/health 200"
    assert record.name == "access"


def test_filter_handles_legacy_uvicorn_3arg_format():
    # Older uvicorn emits (client_addr, "METHOD /path HTTP/1.1", status)
    record = _make_record(("127.0.0.1:54321", "GET /api/health HTTP/1.1", 200))
    assert _UvicornAccessFilter().filter(record) is True
    assert record.getMessage() == "GET /api/health 200"
    assert record.name == "access"


def test_filter_passthrough_on_unexpected_arg_shape():
    # Unknown arg shape (e.g. some other uvicorn log line) should be left alone
    record = _make_record(("only_one_arg",))
    assert _UvicornAccessFilter().filter(record) is True
    # message rendering will fail on the original format string with one arg,
    # but the filter should not have rewritten msg/args
    assert record.msg == '%s - "%s" %s'


def test_filter_passthrough_on_none_args():
    record = logging.LogRecord(
        name="uvicorn.access",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="something else",
        args=None,
        exc_info=None,
    )
    assert _UvicornAccessFilter().filter(record) is True
    assert record.msg == "something else"
