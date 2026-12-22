import json

import httpx
import pytest

from app.infrastructure.llm import bigo_client
from app.infrastructure.llm.bigo_client import BigoClient


def _transport(handler):
    return httpx.MockTransport(handler)


@pytest.fixture(autouse=True)
def _bigo_api_url(monkeypatch):
    monkeypatch.setenv("BIGO_API_URL", "https://gateway.test")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "")


@pytest.mark.critical
@pytest.mark.anyio
async def test_embed_returns_vectors_in_input_order():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [0.3, 0.4]},
                    {"index": 0, "embedding": [0.1, 0.2]},
                ]
            },
        )

    client = BigoClient(transport=_transport(handler))
    vectors = await client.embed("m", ["first", "second"])

    assert vectors == [[0.1, 0.2], [0.3, 0.4]]
    assert calls == ["/token", "/v1/embeddings"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_embed_short_circuits_on_empty_input():
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request expected")

    client = BigoClient(transport=_transport(handler))
    assert await client.embed("m", []) == []


@pytest.mark.critical
@pytest.mark.anyio
async def test_token_is_reused_across_calls():
    token_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_calls
        if request.url.path.endswith("/token"):
            token_calls += 1
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0]}]})

    client = BigoClient(transport=_transport(handler))
    await client.embed("m", ["a"])
    await client.embed("m", ["b"])

    assert token_calls == 1


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_token_expired_during_sleep_is_renewed(monkeypatch):
    token_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_calls
        if request.url.path.endswith("/token"):
            token_calls += 1
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0]}]})

    now = 1_000_000.0
    monkeypatch.setattr(bigo_client.time, "time", lambda: now)
    client = BigoClient(transport=_transport(handler))
    await client.embed("m", ["a"])
    # Een nacht slaapstand: de wandklok loopt door, time.monotonic() niet.
    now += 8 * 3600
    await client.embed("m", ["b"])

    assert token_calls == 2


@pytest.mark.critical
@pytest.mark.anyio
async def test_chat_returns_the_message_content_without_streaming(monkeypatch):
    monkeypatch.setenv("BIGO_API_URL", "https://bigo.test")
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        seen["payload"] = json.loads(request.content)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": '{"intent": "general"}'}}]}
        )

    client = BigoClient(transport=_transport(handler))
    content = await client.chat("gemma-4-31b-stackit", [{"role": "user", "content": "hoi"}], 200, 0)

    assert content == '{"intent": "general"}'
    assert seen["payload"]["stream"] is False
    assert seen["payload"]["max_tokens"] == 200
    assert seen["payload"]["temperature"] == 0


@pytest.mark.critical
@pytest.mark.anyio
async def test_chat_stream_sends_the_temperature(monkeypatch):
    monkeypatch.setenv("BIGO_API_URL", "https://bigo.test")
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        seen["payload"] = json.loads(request.content)
        return httpx.Response(200, text="data: [DONE]\n\n")

    client = BigoClient(transport=_transport(handler))
    async with await client.chat_stream("m", [{"role": "user", "content": "hoi"}], 800, 0) as r:
        await r.aread()

    assert seen["payload"]["stream"] is True
    assert seen["payload"]["temperature"] == 0


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_throttled_call_is_retried(monkeypatch):
    monkeypatch.setattr(bigo_client, "_RETRY_BASE_S", 0.0)
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    client = BigoClient(transport=_transport(handler))

    assert await client.chat("m", [{"role": "user", "content": "hoi"}]) == "ok"
    assert attempts == 2


@pytest.mark.critical
@pytest.mark.anyio
async def test_throttling_that_never_lets_up_still_raises(monkeypatch):
    monkeypatch.setattr(bigo_client, "_RETRY_BASE_S", 0.0)
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        attempts += 1
        return httpx.Response(429)

    client = BigoClient(transport=_transport(handler))

    with pytest.raises(httpx.HTTPStatusError):
        await client.embed("m", ["tekst"])
    assert attempts == bigo_client._RETRY_ATTEMPTS


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_retry_is_skipped_when_it_would_eat_the_callers_budget(monkeypatch):
    """De planner heeft vijf seconden. Sliep de herkansing daarbinnen op, dan
    viel een geknepen aanroep alsnog om -- maar traag in plaats van snel."""
    monkeypatch.setattr(bigo_client, "_RETRY_BASE_S", 30.0)
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        attempts += 1
        return httpx.Response(429)

    client = BigoClient(transport=_transport(handler))

    with pytest.raises(httpx.HTTPStatusError):
        await client.chat("m", [{"role": "user", "content": "hoi"}], budget_s=0.05)
    # Eén poging: slapen zou het budget opmaken, dus geeft hij het meteen op.
    assert attempts == 1


def _models_seen(fail: dict[str, int]):
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        model = json.loads(request.content)["model"]
        seen.append(model)
        if model in fail:
            return httpx.Response(fail[model], json={"error": {"message": "nee"}})
        if json.loads(request.content).get("stream"):
            chunk = {"model": model, "choices": [{"delta": {"content": "ok"}}]}
            return httpx.Response(200, text=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n")
        return httpx.Response(200, json={"choices": [{"message": {"content": model}}]})

    return seen, handler


@pytest.mark.critical
@pytest.mark.anyio
async def test_chat_falls_back_to_the_second_model_when_the_first_keeps_failing(monkeypatch):
    monkeypatch.setattr(bigo_client, "_RETRY_BASE_S", 0.0)
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "reserve")
    seen, handler = _models_seen({"hoofd": 503})

    answer = await BigoClient(transport=_transport(handler)).chat("hoofd", [], 5, 0)

    assert answer == "reserve"
    assert seen == ["hoofd", "hoofd", "hoofd", "reserve"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_model_the_gateway_does_not_know_falls_back(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "reserve")
    seen, handler = _models_seen({"hoofd": 400})

    assert await BigoClient(transport=_transport(handler)).chat("hoofd", [], 5, 0) == "reserve"
    assert seen == ["hoofd", "reserve"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_an_authentication_error_does_not_fall_back(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "reserve")
    seen, handler = _models_seen({"hoofd": 401})

    with pytest.raises(httpx.HTTPStatusError):
        await BigoClient(transport=_transport(handler)).chat("hoofd", [], 5, 0)
    assert seen == ["hoofd"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_without_a_fallback_model_the_error_stays(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "")
    seen, handler = _models_seen({"hoofd": 400})

    with pytest.raises(httpx.HTTPStatusError):
        await BigoClient(transport=_transport(handler)).chat("hoofd", [], 5, 0)
    assert seen == ["hoofd"]


@pytest.mark.critical
@pytest.mark.anyio
async def test_a_stream_falls_back_before_the_first_token(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "reserve")
    seen, handler = _models_seen({"hoofd": 503})
    client = BigoClient(transport=_transport(handler))

    async with await client.chat_stream("hoofd", [], 5, 0) as response:
        lines = [line async for line in response.aiter_lines() if line.startswith("data: {")]

    assert seen == ["hoofd", "reserve"]
    assert json.loads(lines[0][6:])["model"] == "reserve"


@pytest.mark.anyio
async def test_a_question_too_long_for_the_context_window_does_not_fall_back(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "reserve")
    seen: list[str] = []
    message = "The input (284741 tokens) is longer than the model's context length (262144 tokens)."

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        seen.append(json.loads(request.content)["model"])
        return httpx.Response(400, json={"error": {"message": message}})

    client = BigoClient(transport=_transport(handler))

    with pytest.raises(httpx.HTTPStatusError) as raised:
        async with await client.chat_stream("hoofd", [], 5, 0) as response:
            await response.aread()
    assert seen == ["hoofd"]
    assert bigo_client.is_context_overflow(raised.value)


@pytest.mark.critical
@pytest.mark.anyio
async def test_fallback_models_are_tried_in_the_configured_order(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "eerste, tweede")
    seen, handler = _models_seen({"hoofd": 400, "eerste": 404})

    answer = await BigoClient(transport=_transport(handler)).chat("hoofd", [], 5, 0)

    assert (answer, seen) == ("tweede", ["hoofd", "eerste", "tweede"])


@pytest.mark.anyio
async def test_context_window_is_the_smallest_of_the_model_and_its_fallbacks(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "stackit")
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        calls.append(request.url.path)
        return httpx.Response(
            200,
            json={
                "data": [
                    {"id": "charlotte", "context_window": 262144},
                    {"id": "stackit", "context_window": 256000},
                    {"id": "apollo", "context_window": 32768},
                ]
            },
        )

    client = BigoClient(transport=_transport(handler))

    assert await client.context_window("charlotte") == 256000
    assert await client.context_window("apollo") == 32768
    assert calls == ["/v1/models"]


@pytest.mark.anyio
async def test_context_window_assumes_the_smallest_when_the_gateway_cannot_say():
    answers = iter(
        [
            httpx.Response(503),
            httpx.Response(200, json={"data": [{"id": "m", "context_window": 262144}]}),
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        return next(answers)

    client = BigoClient(transport=_transport(handler))

    assert await client.context_window("m") == bigo_client._DEFAULT_CONTEXT_WINDOW
    assert await client.context_window("m") == 262144
