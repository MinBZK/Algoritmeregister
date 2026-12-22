import inspect
from unittest.mock import MagicMock

import pytest

from app.controllers import action, ar_content
from app.controllers.algoritme_version import endpoints
from app.routers import organisation as organisation_router
from app.services.rag import indexer


@pytest.mark.critical
def test_state_change_schedules_a_publication_reindex(monkeypatch):
    scheduled = []
    monkeypatch.setattr(action, "schedule", lambda tasks, job, *args: scheduled.append((job, args)))
    tasks = MagicMock()
    action._after_state_change(tasks, "L1")
    assert scheduled == [(indexer.index_publication, ("L1",))]


@pytest.mark.critical
def test_update_state_by_lars_calls_the_tail():
    source = inspect.getsource(action.update_state_by_lars)
    assert "_after_state_change(background_tasks, lars)" in source


@pytest.mark.critical
def test_remove_one_drops_the_index_rows(monkeypatch):
    removed = []
    monkeypatch.setattr(endpoints, "remove_source", lambda t, i: removed.append((t, i)))
    repo = MagicMock()
    repo.delete_by_lars.return_value = 1
    monkeypatch.setattr(endpoints, "AlgoritmeRepository", lambda db: repo)
    endpoints.remove_one("L1", MagicMock())
    assert removed == [("publication", "L1")]


@pytest.mark.critical
def test_publish_revision_accepts_background_tasks():
    assert "background_tasks" in inspect.signature(ar_content.publish_revision).parameters


@pytest.mark.critical
def test_organisation_routes_take_background_tasks():
    for name in ("post_org", "put_org", "delete_org", "put_org_show_page"):
        handler = getattr(organisation_router, name)
        assert "background_tasks" in inspect.signature(handler).parameters
