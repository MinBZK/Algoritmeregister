import urllib.parse

import httpx
from fastapi import FastAPI, HTTPException, Request
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address
from starlette.datastructures import Headers

from app.core.settings import WebSpellChecker
from app.middleware import get_current_user
from app.utils.logger import get_logger

logger = get_logger(__name__)
spell_check_api = FastAPI(docs_url=None)
# CORS for this mounted app is set on the outer app (middleware/cors.py).

# Headers that describe the visitor or our own infrastructure, not the spellcheck
# request: login data, the visitor's IP and our host name must not reach a third
# party. httpx sets Host and Content-Length for the outbound request.
# Origin and Referer stay: a WebSpellChecker licence can be bound to a domain.
_NOT_FORWARDED = {
    "authorization",
    "content-length",
    "cookie",
    "forwarded",
    "host",
    "x-real-ip",
}


@spell_check_api.post("/")
async def forward_spellcheck_request(request: Request):
    """
    This endpoint serves as a forwarding interface to the WebSpellChecker API.
    It receives a POST request from the WebSpellChecker SDK.
    The request body received from this SDK contains the 'customerid' parameter, which represents the user token.
    The token is authenticated and the request is forwarded to the WebSpellChecker API.
    """
    request_body = await request.body()
    token = _parse_token(request_body)
    if token is None:
        raise HTTPException(401, "TOKEN_NOT_FOUND")
    get_current_user(token)

    async with httpx.AsyncClient() as client:
        webspellchecker_settings = WebSpellChecker()
        request_body = request_body.replace(
            b"customerid=" + token.encode(),
            b"customerid="
            + webspellchecker_settings.webspellchecker_api_key.get_secret_value().encode(),
        )
        response = await client.request(
            method="POST",
            url=webspellchecker_settings.webspellchecker_url,
            headers=_forwardable_headers(request.headers),
            content=request_body,
        )
        return response.json()


def _parse_token(request_body: bytes) -> str | None:
    parsed_body = urllib.parse.parse_qs(request_body.decode())
    values = parsed_body.get("customerid")
    return values[0] if values else None


def _forwardable_headers(headers: Headers) -> dict[str, str]:
    return {
        name: value
        for name, value in headers.items()
        if name not in _NOT_FORWARDED and not name.startswith("x-forwarded-")
    }


limiter = Limiter(key_func=get_remote_address, default_limits=["160/minute"])
spell_check_api.state.limiter = limiter
spell_check_api.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # ty:ignore[invalid-argument-type]
spell_check_api.add_middleware(SlowAPIMiddleware)
