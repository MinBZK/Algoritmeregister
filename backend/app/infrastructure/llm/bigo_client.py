import asyncio
import functools
import time
from contextlib import AsyncExitStack, asynccontextmanager

import httpx

from app.core.settings import Bigo
from app.utils.logger import get_logger

logger = get_logger(__name__)

# De gateway knijpt ook bij één vraag tegelijk: in een sequentiële eval viel de
# planner 36 keer terug op 'general' door een 429, en de bezoeker kreeg een
# vager antwoord zonder dat iets dat meldde.
_RETRY_STATUSES = {429, 502, 503}
_RETRY_ATTEMPTS = 3
_RETRY_BASE_S = 0.25
# ponytail: plafond op de wachttijd; een langere Retry-After halen we toch niet
# binnen planner_timeout_s. Bij structurele throttling hoort een wachtrij, geen
# langere sleep.
_RETRY_MAX_S = 2.0
# Zegt de gateway niets, dan het venster van de huidige modellen (262k en 256k).
_DEFAULT_CONTEXT_WINDOW = 250_000


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    header = response.headers.get("Retry-After", "")
    if header.isdigit():
        return min(float(header), _RETRY_MAX_S)
    return _RETRY_BASE_S * 2**attempt


def says_context_overflow(message: str) -> bool:
    return "longer than the model's context length" in message


def is_context_overflow(error: Exception) -> bool:
    if not isinstance(error, httpx.HTTPStatusError) or error.response.status_code != 400:
        return False
    try:
        return says_context_overflow(error.response.text)
    except httpx.ResponseNotRead:
        return False


def _another_model_may_help(error: Exception) -> bool:
    # Een te lange vraag is op de terugvaller (stackit, 256k) ook te lang; die
    # gaf in plaats van de 400 een 429, en de bezoeker las "even te druk".
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code not in (401, 403) and not is_context_overflow(error)
    return isinstance(error, httpx.TransportError)


def _reason(error: Exception) -> str:
    if isinstance(error, httpx.HTTPStatusError):
        return str(error.response.status_code)
    return type(error).__name__


class BigoClient:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        settings = Bigo()
        self._client_id = settings.bigo_client_id
        self._client_secret = settings.bigo_client_secret.get_secret_value()
        self._http = httpx.AsyncClient(
            base_url=settings.bigo_api_url.rstrip("/"),
            timeout=30.0,
            transport=transport,
        )
        self._token: str | None = None
        self._expires_at: float = 0.0
        self._fallbacks = [m.strip() for m in settings.llm_fallback_models.split(",") if m.strip()]
        self._context_windows: dict[str, int] | None = None

    def _models(self, model: str) -> list[str]:
        return [model, *(m for m in self._fallbacks if m != model)]

    def _fall_back(self, models: list[str], position: int, error: Exception) -> bool:
        if position == len(models) - 1 or not _another_model_may_help(error):
            return False
        logger.warning(
            "Model %s faalde (%s); terugval op %s",
            models[position],
            _reason(error),
            models[position + 1],
        )
        return True

    async def _headers(self) -> dict[str, str]:
        # De wandklok, niet time.monotonic(): die staat stil tijdens slaapstand, en na het
        # ontwaken bleef een allang verlopen token in gebruik (elke aanroep een 401).
        if self._token and time.time() < self._expires_at:
            return {"Authorization": f"Bearer {self._token}"}

        response = await self._http.post(
            "/token",
            data={
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "grant_type": "client_credentials",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        response.raise_for_status()
        payload = response.json()
        self._token = payload["access_token"]
        # 80% of the declared lifetime, so clock skew never presents an expired token.
        self._expires_at = time.time() + payload.get("expires_in", 300) * 0.8
        return {"Authorization": f"Bearer {self._token}"}

    async def _post(self, url: str, payload: dict, deadline: float | None = None) -> httpx.Response:
        """`deadline` is een monotone tijdstempel waarop de aanroeper het opgeeft.

        Zonder die grens sliep de herkansing binnen het budget van de aanroeper
        op: de planner heeft 5 seconden, en een geknepen aanroep verbruikte die
        aan wachten om alsnog om te vallen. Wat eerst snel faalde, faalde
        daarna traag. Weet de herkansing van de deadline, dan probeert hij het
        alleen nog als er tijd voor is.
        """
        for attempt in range(_RETRY_ATTEMPTS):
            response = await self._http.post(url, json=payload, headers=await self._headers())
            if response.status_code not in _RETRY_STATUSES or attempt == _RETRY_ATTEMPTS - 1:
                break
            delay = _retry_delay(response, attempt)
            if deadline is not None and time.monotonic() + delay >= deadline:
                # Slapen zou het budget opmaken; dan is nu opgeven eerlijker,
                # want de aanroeper kan met de tijd die rest nog iets doen.
                break
            await asyncio.sleep(delay)
        response.raise_for_status()
        return response

    async def context_window(self, model: str) -> int:
        """Het kleinste venster van het model en zijn terugvallers: de stroom kan
        halverwege de keten uitkomen bij een ander model."""
        if self._context_windows is None:
            try:
                response = await self._http.get("/v1/models", headers=await self._headers())
                response.raise_for_status()
                self._context_windows = {
                    m["id"]: int(m["context_window"])
                    for m in response.json()["data"]
                    if m.get("context_window")
                }
            except (httpx.HTTPError, KeyError, TypeError, ValueError):
                logger.warning(
                    "Contextvensters niet op te halen; %s aangenomen", _DEFAULT_CONTEXT_WINDOW
                )
                return _DEFAULT_CONTEXT_WINDOW
        return min(
            self._context_windows.get(m, _DEFAULT_CONTEXT_WINDOW) for m in self._models(model)
        )

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        response = await self._post("/v1/embeddings", {"model": model, "input": texts})
        data = response.json()["data"]
        return [item["embedding"] for item in sorted(data, key=lambda x: x["index"])]

    async def chat(
        self,
        model: str,
        messages: list[dict],
        max_tokens: int | None = None,
        temperature: float | None = None,
        budget_s: float | None = None,
    ) -> str:
        payload: dict = {"model": model, "messages": messages, "stream": False}
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if temperature is not None:
            payload["temperature"] = temperature
        deadline = time.monotonic() + budget_s if budget_s is not None else None
        models = self._models(model)
        for position, current in enumerate(models):
            try:
                response = await self._post(
                    "/v1/chat/completions", {**payload, "model": current}, deadline
                )
                return response.json()["choices"][0]["message"]["content"]
            except (httpx.HTTPStatusError, httpx.TransportError) as error:
                out_of_time = deadline is not None and time.monotonic() >= deadline
                if out_of_time or not self._fall_back(models, position, error):
                    raise
        raise AssertionError("unreachable")

    async def chat_stream(
        self,
        model: str,
        messages: list[dict],
        max_tokens: int | None = None,
        temperature: float | None = None,
    ):
        headers = await self._headers()
        payload: dict = {"model": model, "messages": messages, "stream": True}
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if temperature is not None:
            payload["temperature"] = temperature

        models = self._models(model)

        @asynccontextmanager
        async def _stream():
            # Alleen vóór het eerste token: daarna heeft de bezoeker al een half antwoord.
            async with AsyncExitStack() as stack:
                for position, current in enumerate(models):
                    attempt = AsyncExitStack()
                    try:
                        response = await attempt.enter_async_context(
                            self._http.stream(
                                "POST",
                                "/v1/chat/completions",
                                json={**payload, "model": current},
                                headers=headers,
                                timeout=httpx.Timeout(60.0),
                            )
                        )
                        if response.is_error:
                            await response.aread()
                        response.raise_for_status()
                    except (httpx.HTTPStatusError, httpx.TransportError) as error:
                        await attempt.aclose()
                        if not self._fall_back(models, position, error):
                            raise
                        continue
                    stack.push_async_callback(attempt.aclose)
                    yield response
                    return

        return _stream()


@functools.cache
def get_bigo_client() -> BigoClient:
    return BigoClient()
