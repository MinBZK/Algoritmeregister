"""`get_ak_page`'s docstring calls out a precedence rule that "must not be
swapped": a live page at a path always wins over a redirect that happens to
point at the same path. Untested until now. Repository is monkeypatched --
no real DB needed.
"""

import pytest
from fastapi.testclient import TestClient

from app import schemas
from app.crud.ak_page import AkPageRepository
from app.domain.ak_content import AkPageType
from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def page(path: str, title: str = "Titel") -> schemas.AkPageWithContent:
    return schemas.AkPageWithContent(
        id=1, path=path, page_type=AkPageType.PAGE, title=title, body="inhoud"
    )


def _fail_if_called(self, path):
    raise AssertionError("redirect lookup must not run when the live page exists")


class TestGetAkPage:
    def test_a_live_page_is_returned_directly(self, client, monkeypatch):
        monkeypatch.setattr(
            AkPageRepository,
            "get_page_with_content",
            lambda self, path: page(path, title="Live pagina"),
        )
        monkeypatch.setattr(AkPageRepository, "get_page_by_redirect", _fail_if_called)

        response = client.get("/api/algoritmekader/page/onderwerpen/bias")

        assert response.status_code == 200
        assert response.json()["title"] == "Live pagina"

    def test_falls_back_to_a_redirect_when_no_live_page_exists(self, client, monkeypatch):
        monkeypatch.setattr(AkPageRepository, "get_page_with_content", lambda self, path: None)
        monkeypatch.setattr(
            AkPageRepository,
            "get_page_by_redirect",
            lambda self, path: page(path, title="Doel van de redirect"),
        )

        response = client.get("/api/algoritmekader/page/oude-url")

        assert response.status_code == 200
        assert response.json()["title"] == "Doel van de redirect"

    def test_404_when_neither_a_page_nor_a_redirect_exists(self, client, monkeypatch):
        monkeypatch.setattr(AkPageRepository, "get_page_with_content", lambda self, path: None)
        monkeypatch.setattr(AkPageRepository, "get_page_by_redirect", lambda self, path: None)

        response = client.get("/api/algoritmekader/page/does-not-exist")

        assert response.status_code == 404


class TestGetAkNavigation:
    def test_returns_the_navigation_tree(self, client, monkeypatch):
        node = schemas.AkPageTreeNode(
            id=1,
            parent_id=None,
            page_type=AkPageType.PAGE,
            slug="onderwerpen",
            path="/onderwerpen",
            position=0,
            depth=0,
            in_navigation=True,
            hide_path=False,
        )
        monkeypatch.setattr(AkPageRepository, "get_navigation_tree", lambda self: [node])

        response = client.get("/api/algoritmekader/navigation")

        assert response.status_code == 200
        assert response.json()[0]["slug"] == "onderwerpen"


class TestGetAkRelatedPages:
    def test_forwards_the_query_params_to_the_repository(self, client, monkeypatch):
        captured = {}

        def fake(self, page_type, *, taxonomy_type, taxonomy_value, relation_target_path):
            captured["page_type"] = page_type
            captured["taxonomy_value"] = taxonomy_value
            return []

        monkeypatch.setattr(AkPageRepository, "get_related_pages", fake)

        response = client.get(
            "/api/algoritmekader/pages",
            params={"page_type": "VEREISTE", "taxonomy_value": "data"},
        )

        assert response.status_code == 200
        assert captured["page_type"] == AkPageType.VEREISTE
        assert captured["taxonomy_value"] == "data"
