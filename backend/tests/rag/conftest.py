import pytest


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def no_local_traces(monkeypatch):
    monkeypatch.setenv("RAG_TRACE_URL", "")


@pytest.fixture(autouse=True)
def charlotte_context_window(monkeypatch):
    from app.services.rag import chat

    async def window():
        return 262_144

    monkeypatch.setattr(chat, "_context_window", window)
