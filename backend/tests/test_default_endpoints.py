"""`get_sitemap_urls` looped over `AkPageRepository(db).get_sitemap_entries()`
twice -- a copy-paste bug that doubled every AK page in sitemap.xml. Fixed by
removing the duplicate loop; `test_does_not_duplicate_ak_page_entries` below
guards against it coming back.

The DB dependency is replaced with an in-memory fake rather than a real
session: `get_sitemap_urls` only ever calls `.execute(stmt).scalars().all()`
(algorithms) or hands the session straight to `AkPageRepository`, whose own
method is monkeypatched here -- so no real query ever needs to run.
"""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app import schemas
from app.crud.ak_page import AkPageRepository
from app.main import app
from app.middleware.middleware import get_db


class _FakeScalars:
    def __init__(self, items):
        self._items = items

    def all(self):
        return self._items


class _FakeResult:
    def __init__(self, items):
        self._items = items

    def scalars(self):
        return _FakeScalars(self._items)

    def execute(self, *_args, **_kwargs):
        return self


class _FakeDb:
    def execute(self, *_args, **_kwargs):
        return _FakeResult([])


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = lambda: _FakeDb()
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)


class TestGetSitemapUrls:
    def test_does_not_duplicate_ak_page_entries(self, client, monkeypatch):
        entries = [
            schemas.AkSitemapEntryOut(path="/index", lastmod=datetime(2026, 1, 1)),
            schemas.AkSitemapEntryOut(path="/onderwerpen/bias", lastmod=datetime(2026, 1, 2)),
        ]
        monkeypatch.setattr(AkPageRepository, "get_sitemap_entries", lambda self: entries)

        response = client.get("/api/sitemap-urls")

        assert response.status_code == 200
        locs = [row["loc"] for row in response.json()]
        assert locs == ["/nl/algoritmekader", "/nl/algoritmekader/onderwerpen/bias"]

    def test_root_ak_page_maps_to_the_bare_algoritmekader_url(self, client, monkeypatch):
        monkeypatch.setattr(
            AkPageRepository,
            "get_sitemap_entries",
            lambda self: [schemas.AkSitemapEntryOut(path="/index", lastmod=datetime(2026, 1, 1))],
        )

        response = client.get("/api/sitemap-urls")

        assert response.json()[0]["loc"] == "/nl/algoritmekader"

    def test_empty_when_nothing_is_published(self, client, monkeypatch):
        monkeypatch.setattr(AkPageRepository, "get_sitemap_entries", lambda self: [])

        response = client.get("/api/sitemap-urls")

        assert response.json() == []


class TestHealthAndReady:
    def test_health_returns_ok_without_touching_the_database(self):
        response = TestClient(app).get("/api/health")
        assert response.status_code == 200
        assert response.json() == "OK"

    def test_ready_runs_a_db_roundtrip(self, client):
        response = client.get("/api/ready")
        assert response.status_code == 200
        assert response.json() == "OK"


class TestGetConfig:
    def test_returns_the_keycloak_public_settings(self):
        response = TestClient(app).get("/api/config")

        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"keycloak_uri", "keycloak_realm", "keycloak_client"}
