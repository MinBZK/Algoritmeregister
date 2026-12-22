import asyncio
import hashlib
import json
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime, time

from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import FastAPI, Request, Response
from fastapi_cache import FastAPICache
from fastapi_cache.backends.inmemory import InMemoryBackend
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask
from starlette.middleware.gzip import GZipMiddleware

from app.bootstrap.app import (
    api,
    domain_error_handler,
    json_decode_error_handler,
    value_error_handler,
)
from app.core.settings import Settings
from app.domain.errors import DomainError
from app.middleware.access_log import AccessLogMiddleware
from app.middleware.cors import PathScopedCORSMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.public_rate_limiter import public_limiter
from app.routers.public import (
    aggregations,
    ak_page,
    algorithm,
    chat,
    dashboard,
    default,
    downloads,
    ida,
    media,
    organisation,
    organisation_details,
    precomputed_values,
    static_content,
    templates,
)
from app.spell_checker import spell_check_api
from app.utils.logger import configure_logging, get_logger

logger = get_logger(__name__)
# Only do automatic data loading on the public website
env_settings = Settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    # Awaited, not backgrounded: `@cache` asserts the backend is initialised,
    # so a request arriving before startup() got its turn would 500. That now
    # includes /api/static-content, which the frontend renders every page
    # through. cache_clearing() loops forever, so that one stays a task.
    await startup()
    app.state.tasks = [asyncio.create_task(cache_clearing())]
    yield


async def startup():
    def key_builder(
        func: Callable,
        namespace: str | None = None,
        request: Request | None = None,
        response: Response | None = None,
        args: tuple | None = None,
        kwargs: dict | None = None,
    ):
        """
        Builds a key for the caching based off of the function parameters.
        Same as default_key_builder, but it removes a kwarg with type == Session,
        to avoid detecting a false difference between calls. Session is a unique
        object every call.
        """
        if not kwargs:
            filtered_kwargs = None
        else:
            filtered_kwargs = {k: v for k, v in kwargs.items() if not isinstance(v, Session)}
        cache_key = hashlib.md5(  # nosec:B303
            f"{func.__module__}: {func.__name__}: {args}: {filtered_kwargs}".encode(),  # ty:ignore[unresolved-attribute]
            usedforsecurity=False,
        ).hexdigest()
        return f"{namespace or ''}:{cache_key}"

    FastAPICache.init(InMemoryBackend(), key_builder=key_builder)


async def cache_clearing(interval: int = 60):
    """
    Clears the cache if it is just past midnight
    """
    while True:
        await asyncio.sleep(interval)
        current_time = datetime.now().time()
        start_time = time(0, 0)
        end_time = time(0, 1)
        if start_time <= current_time <= end_time:
            logger.info("Clearing cache")
            await FastAPICache.clear(namespace="dashboard")


_MAX_BODY_PREVIEW = 256


def _redact_body(body: bytes | None) -> str:
    """Truncate request bodies for debug logging — full bodies may contain
    PII/credentials, so we cap the preview and never log the rest."""
    if not body:
        return ""
    preview = body[:_MAX_BODY_PREVIEW].decode("utf-8", errors="replace")
    suffix = "…<truncated>" if len(body) > _MAX_BODY_PREVIEW else ""
    return f"{preview}{suffix}"


def log_info(req_body, req_meth, req_url, res_status):
    body_preview = _redact_body(req_body)
    if body_preview:
        logger.info(
            "Req Method: %s, Req URL: %s, Res Status: %s, Req Body: %s",
            req_meth,
            req_url,
            res_status,
            body_preview,
        )
    else:
        logger.info(
            "Req Method: %s, Req URL: %s, Res Status: %s",
            req_meth,
            req_url,
            res_status,
        )


app = FastAPI(
    docs_url="/api-docs",
    openapi_url="/api/openapi.json",
    title="Application API",
    swagger_ui_parameters={"displayRequestDuration": True},
    lifespan=lifespan,
)
limiter = Limiter(key_func=get_remote_address, default_limits=["25/minute"])
api.state.limiter = limiter
api.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # ty:ignore[invalid-argument-type]
api.add_middleware(SlowAPIMiddleware)

app.state.limiter = public_limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # ty:ignore[invalid-argument-type]
# The public app carried no DomainError/JSONDecodeError handlers, so a
# domain error on a public route surfaced as a 500. Register the same two the
# aanleverapi app already uses.
app.add_exception_handler(DomainError, domain_error_handler)  # ty:ignore[invalid-argument-type]
app.add_exception_handler(json.JSONDecodeError, json_decode_error_handler)  # ty:ignore[invalid-argument-type]
app.add_exception_handler(ValueError, value_error_handler)  # ty:ignore[invalid-argument-type]
app.add_middleware(SlowAPIMiddleware)

app.include_router(dashboard.router, prefix="/api", tags=["Dashboard"])
app.include_router(algorithm.router, prefix="/api", tags=["Algoritmebeschrijvingen"])
app.include_router(aggregations.router, prefix="/api", tags=["Dashboard"])
app.include_router(organisation.router, prefix="/api", tags=["Organisaties"])
app.include_router(
    organisation_details.router,
    prefix="/api/organisation-details",
    tags=["Organisaties"],
)
app.include_router(downloads.router, prefix="/api", tags=["Downloads"])
app.include_router(default.router, prefix="/api", tags=["Miscellaneous"])
app.include_router(static_content.router, tags=["Static content"])
app.include_router(precomputed_values.router, prefix="/api", tags=["Algoritmebeschrijvingen"])
app.include_router(templates.router, prefix="/api", tags=["Templates"])
app.include_router(ak_page.router, prefix="/api", tags=["Algoritmekader"])
app.include_router(media.router, prefix="/api", tags=["Algoritmekader"])
app.include_router(chat.router, prefix="/api", tags=["Algoritmekader assistent"])
app.include_router(ida.router, prefix="/ida/api", tags=["IDA widget"])

app.mount("/aanleverapi", api)
app.mount("/spellcheck", spell_check_api)

app.add_middleware(PathScopedCORSMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
# The JSON this serves compresses ~8x -- /api/static-content alone went out at
# 113 kB uncompressed on every server-rendered page. Level 6 rather than
# Starlette's default 9: within a percent or two on size for a fraction of the
# CPU, which matters on a single-worker process.
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)
app.add_middleware(AccessLogMiddleware)
app.add_middleware(CorrelationIdMiddleware)

if env_settings.debugger_logging:

    @app.middleware("http")
    async def request_response_logging_middleware(request: Request, call_next):

        req_body = await request.body()
        response = await call_next(request)

        res_body = b""
        async for chunk in response.body_iterator:
            res_body += chunk

        task = BackgroundTask(log_info, req_body, request.method, request.url, response.status_code)
        return Response(
            content=res_body,
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=response.media_type,
            background=task,
        )
