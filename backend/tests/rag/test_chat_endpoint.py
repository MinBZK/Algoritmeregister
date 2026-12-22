import pytest
from fastapi.testclient import TestClient

from app.public_rate_limiter import public_limiter


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """slowapi keys all TestClient traffic in this module to one address
    against the endpoint's 10/minute -- without a reset between tests the
    module flakes with 429s well before it uses up its own request budget.
    """
    public_limiter.reset()
    yield


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ENABLE_CHATBOT", "True")
    monkeypatch.setenv("BIGO_CLIENT_ID", "test-client")
    from app.main import app

    return TestClient(app)


@pytest.mark.critical
def test_chat_is_unavailable_while_the_feature_flag_is_off(monkeypatch):
    monkeypatch.setenv("ENABLE_CHATBOT", "False")
    monkeypatch.setenv("BIGO_CLIENT_ID", "test-client")
    from app.main import app

    response = TestClient(app).post("/api/chat", json={"message": "Hallo", "history": []})
    assert response.status_code == 503


@pytest.mark.critical
def test_chat_is_unavailable_while_the_gateway_is_unconfigured(monkeypatch):
    monkeypatch.setenv("ENABLE_CHATBOT", "True")
    monkeypatch.setenv("BIGO_CLIENT_ID", "")
    from app.main import app

    response = TestClient(app).post("/api/chat", json={"message": "Hallo", "history": []})
    assert response.status_code == 503


@pytest.mark.critical
def test_an_empty_message_is_rejected(client):
    assert client.post("/api/chat", json={"message": "   ", "history": []}).status_code == 422


@pytest.mark.critical
def test_an_overlong_message_is_rejected(client):
    response = client.post("/api/chat", json={"message": "a" * 1001, "history": []})
    assert response.status_code == 422


def _capture_history(monkeypatch) -> dict:
    seen: dict = {}

    async def fake_stream(message, history):
        seen["history"] = history
        yield "ok"

    monkeypatch.setattr("app.routers.public.chat.stream_answer", fake_stream)
    return seen


@pytest.mark.critical
def test_a_long_conversation_keeps_its_newest_twenty_turns(client, monkeypatch):
    seen = _capture_history(monkeypatch)
    history = [{"role": "user", "content": f"beurt {n}"} for n in range(25)]

    response = client.post("/api/chat", json={"message": "Hallo", "history": history})

    assert response.status_code == 200
    assert [turn["content"] for turn in seen["history"]] == [f"beurt {n}" for n in range(5, 25)]


@pytest.mark.critical
def test_a_valid_request_streams_the_service_output(client, monkeypatch):
    async def fake_stream(message, history):
        yield "Hallo"
        yield " wereld"

    monkeypatch.setattr("app.routers.public.chat.stream_answer", fake_stream)

    response = client.post("/api/chat", json={"message": "Hallo", "history": []})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.text == "Hallo wereld"


def test_an_oversized_history_is_trimmed_not_rejected(client, monkeypatch):
    """Een 422 laat de bezoeker vastlopen: elke volgende vraag stuurt dezelfde
    geschiedenis mee."""
    seen = _capture_history(monkeypatch)
    history = [{"role": "assistant", "content": f"{n:02}" + "x" * 30_000} for n in range(12)]

    response = client.post("/api/chat", json={"message": "hoi", "history": history})

    assert response.status_code == 200
    kept = [turn["content"][:2] for turn in seen["history"]]
    assert kept == [f"{n:02}" for n in range(2, 12)]
    assert all(len(turn["content"]) == 10_000 for turn in seen["history"])


def test_the_longest_conversation_the_widget_builds_goes_through_whole(client, monkeypatch):
    """Tien vragen van de maximale lengte en tien antwoorden van _MAX_TOKENS."""
    seen = _capture_history(monkeypatch)
    history = []
    for _ in range(10):
        history.append({"role": "user", "content": "v" * 1000})
        history.append({"role": "assistant", "content": "a" * 8300})

    response = client.post("/api/chat", json={"message": "hoi", "history": history})

    assert response.status_code == 200
    assert len(seen["history"]) == 20


def test_empty_turns_are_dropped(client, monkeypatch):
    seen = _capture_history(monkeypatch)
    history = [
        {"role": "user", "content": "vraag"},
        {"role": "assistant", "content": "  "},
        {"role": "user", "content": "nog een"},
    ]

    response = client.post("/api/chat", json={"message": "hoi", "history": history})

    assert response.status_code == 200
    assert [turn["content"] for turn in seen["history"]] == ["vraag", "nog een"]
