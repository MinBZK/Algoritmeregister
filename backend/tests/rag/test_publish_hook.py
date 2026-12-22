import pytest

from app.controllers import ak_page


class FakeBackgroundTasks:
    def __init__(self):
        self.tasks = []

    def add_task(self, func, *args, **kwargs):
        self.tasks.append((func.__name__, args))


@pytest.mark.critical
def test_publishing_schedules_an_index_of_that_page(monkeypatch):
    monkeypatch.setenv("BIGO_CLIENT_ID", "test-client")
    tasks = FakeBackgroundTasks()

    ak_page.schedule_rag_index(tasks, [42], published=True)

    assert tasks.tasks == [("index_page", (42,))]


@pytest.mark.critical
def test_unpublishing_a_subtree_schedules_one_deindex_for_all_of_it(monkeypatch):
    monkeypatch.setenv("BIGO_CLIENT_ID", "test-client")
    tasks = FakeBackgroundTasks()

    ak_page.schedule_rag_index(tasks, [42, 43, 44], published=False)

    assert tasks.tasks == [("deindex_pages", ([42, 43, 44],))]


@pytest.mark.critical
def test_publishing_several_pages_schedules_one_index_each(monkeypatch):
    monkeypatch.setenv("BIGO_CLIENT_ID", "test-client")
    tasks = FakeBackgroundTasks()

    ak_page.schedule_rag_index(tasks, [1, 2], published=True)

    assert tasks.tasks == [("index_page", (1,)), ("index_page", (2,))]


@pytest.mark.critical
def test_an_empty_page_list_schedules_nothing(monkeypatch):
    monkeypatch.setenv("BIGO_CLIENT_ID", "test-client")
    tasks = FakeBackgroundTasks()

    ak_page.schedule_rag_index(tasks, [], published=True)
    ak_page.schedule_rag_index(tasks, [], published=False)

    assert tasks.tasks == []


@pytest.mark.critical
def test_publishing_schedules_nothing_when_the_gateway_has_no_credentials(monkeypatch):
    monkeypatch.setenv("BIGO_CLIENT_ID", "")
    tasks = FakeBackgroundTasks()

    ak_page.schedule_rag_index(tasks, [42], published=True)

    assert tasks.tasks == []


@pytest.mark.critical
def test_unpublishing_schedules_nothing_when_the_gateway_has_no_credentials(monkeypatch):
    monkeypatch.setenv("BIGO_CLIENT_ID", "")
    tasks = FakeBackgroundTasks()

    ak_page.schedule_rag_index(tasks, [42, 43], published=False)

    assert tasks.tasks == []
