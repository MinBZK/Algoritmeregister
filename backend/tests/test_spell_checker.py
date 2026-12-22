from typing import ClassVar

import pytest
from fastapi.testclient import TestClient

from app import spell_checker
from app.spell_checker import _parse_token, spell_check_api


class TestParseToken:
    def test_extracts_the_customerid_value(self):
        assert _parse_token(b"customerid=abc123") == "abc123"

    def test_ignores_other_form_fields(self):
        assert _parse_token(b"text=hello&customerid=abc123&lang=nl") == "abc123"


class _FakeResponse:
    def json(self):
        return {"forwarded": True}


class _FakeAsyncClient:
    """Records the request `httpx.AsyncClient` would have sent, instead of
    actually calling out to the WebSpellChecker API."""

    captured: ClassVar[dict] = {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    async def request(self, **kwargs):
        _FakeAsyncClient.captured = kwargs
        return _FakeResponse()


@pytest.fixture
def fake_httpx(monkeypatch):
    monkeypatch.setattr(spell_checker.httpx, "AsyncClient", _FakeAsyncClient)
    monkeypatch.setenv("WEBSPELLCHECKER_API_KEY", "real-server-key")
    monkeypatch.setenv("WEBSPELLCHECKER_URL", "https://wsc.example/check")
    yield _FakeAsyncClient
    _FakeAsyncClient.captured = {}


class TestForwardSpellcheckRequest:
    def test_swaps_the_client_token_for_the_server_api_key(self, fake_httpx):
        client = TestClient(spell_check_api)

        response = client.post(
            "/",
            content=b"customerid=client-token&text=hallo",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

        assert response.status_code == 200
        assert response.json() == {"forwarded": True}
        forwarded_body = fake_httpx.captured["content"]
        assert b"customerid=real-server-key" in forwarded_body
        assert b"client-token" not in forwarded_body

    def test_forwards_to_the_configured_url_and_leaves_content_length_to_httpx(self, fake_httpx):
        client = TestClient(spell_check_api)
        client.post(
            "/",
            content=b"customerid=x",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

        assert fake_httpx.captured["url"] == "https://wsc.example/check"
        assert fake_httpx.captured["method"] == "POST"
        assert "content-length" not in fake_httpx.captured["headers"]
