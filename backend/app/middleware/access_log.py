import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.utils.logger import get_logger

_logger = get_logger("access")


def _client_ip(request: Request) -> str | None:
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",", 1)[0].strip() or None
    return request.client.host if request.client else None


def _response_bytes(response: Response) -> int | None:
    cl = response.headers.get("content-length")
    return int(cl) if cl and cl.isdigit() else None


class AccessLogMiddleware(BaseHTTPMiddleware):
    """Emit one access line per HTTP request.

    Rich (dev) renders the compact form: `METHOD path status duration_ms`.
    JSON (prod) additionally carries structured fields — client_ip,
    user_agent, referer, response_bytes — so a log aggregator can filter
    and aggregate without parsing the message string.

    Runs inside CorrelationIdMiddleware so the correlation_id context var
    is populated. uvicorn.access is silenced in configure_logging().
    """

    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        response: Response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000)
        _logger.info(
            "%s %s %s %dms",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
                "client_ip": _client_ip(request),
                "user_agent": request.headers.get("user-agent"),
                "referer": request.headers.get("referer"),
                "response_bytes": _response_bytes(response),
            },
        )
        return response
