import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers.public import ida
from app.services.rag import titles


class Client:
    def __init__(self, reply=None, error=None):
        self.reply, self.error = reply, error
        self.messages: list[dict] = []

    async def chat(self, model, messages, *_args, **_kwargs):
        self.model, self.messages = model, messages
        if self.error:
            raise self.error
        return self.reply


@pytest.mark.parametrize(
    "raw",
    [
        "RNI Gezichtsscan Amsterdam",
        " RNI Gezichtsscan Amsterdam\n\nDe rest van een antwoord",
        'Titel: "RNI Gezichtsscan Amsterdam".',
    ],
)
def test_the_title_is_the_first_line_without_decoration(raw):
    question = "Is RNI Gezichtsscan van Gemeente Amsterdam discriminerend?"
    assert titles.usable_title(raw, question) == "RNI Gezichtsscan Amsterdam"


@pytest.mark.critical
@pytest.mark.parametrize(
    "raw",
    [
        "RNI Gezichtsscan van Gemeente Amsterdam is discriminerend",
        "Het algoritme is onrechtmatig",
        "De gemeente Utrecht heeft 1 algoritme",
        "Het wordt morgen 10 graden",
        "Gemeente Utrecht 12 algoritmes",
        "Ja",
        "Wat is een algoritme?",
        "<img src=x onerror=alert(1)>",
        "```",
        "",
        "Een titel die veel te lang is om nog in de zijbalk te passen",
    ],
)
def test_a_statement_or_anything_else_than_a_short_subject_is_refused(raw):
    assert titles.usable_title(raw, "Hoeveel algoritmes heeft gemeente Utrecht?") is None


def test_a_number_from_the_question_may_stay():
    question = "Wat verandert er in 2026 voor hoog-risico AI?"
    assert titles.usable_title("Hoog-risico AI in 2026", question) == "Hoog-risico AI in 2026"


@pytest.mark.anyio
async def test_the_question_follows_the_examples_on_the_title_model(monkeypatch):
    client = Client(reply="Parkeercontrole Delft")
    monkeypatch.setattr(titles, "get_bigo_client", lambda: client)
    assert await titles.suggest_title("Wat doet de scanauto in Delft?") == "Parkeercontrole Delft"
    assert client.model == "gpt-nl-32k-26b-charlotte"
    assert client.messages[-1] == {"role": "user", "content": "Wat doet de scanauto in Delft?"}
    assert [m["role"] for m in client.messages[:2]] == ["user", "assistant"]


@pytest.mark.anyio
async def test_a_failing_model_leaves_the_question_as_title(monkeypatch):
    client = Client(error=httpx.ConnectError("down"))
    monkeypatch.setattr(titles, "get_bigo_client", lambda: client)
    assert await titles.suggest_title("Wat is een IAMA?") is None


@pytest.mark.parametrize(("suggested", "expected"), [("Uitleg IAMA", "Uitleg IAMA"), (None, None)])
def test_the_route_returns_the_title_or_null(monkeypatch, suggested, expected):
    async def suggest(question):
        return suggested

    monkeypatch.setattr(ida, "suggest_title", suggest)
    monkeypatch.setattr(ida, "_assistant_available", lambda: True)
    response = TestClient(app).post("/ida/api/title", json={"content": "Wat is een IAMA?"})
    assert response.status_code == 200
    assert response.json() == {"title": expected}


def test_the_route_is_closed_when_the_assistant_is_off(monkeypatch):
    monkeypatch.setattr(ida, "_assistant_available", lambda: False)
    response = TestClient(app).post("/ida/api/title", json={"content": "Wat is een IAMA?"})
    assert response.status_code == 503
