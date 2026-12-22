import logging

from asgi_correlation_id import CorrelationIdFilter
from pythonjsonlogger import jsonlogger
from rich.logging import RichHandler

from app.core.settings import Settings

_NOISY_LOGGERS = ("sqlalchemy.engine", "httpx", "httpcore", "keycloak")
_UVICORN_LOGGERS = ("uvicorn", "uvicorn.access", "uvicorn.error")
# Truncate the displayed correlation id to keep terminal columns tight; the
# full uuid is still returned in the X-Request-ID response header. Default
# placeholder renders cleanly outside a request context (startup, background).
_CORRELATION_FILTER = CorrelationIdFilter(uuid_length=8, default_value="-")


class _UvicornAccessFilter(logging.Filter):
    """Rewrite uvicorn.access records to a compact `METHOD path status` form.

    uvicorn ≥0.30 emits `(client_addr, method, full_path, http_version,
    status)` while older versions emit `(client_addr, request_line, status)`.
    Both shapes are normalised here.
    """

    @staticmethod
    def _compact_args(args: tuple[object, ...]) -> tuple[object, object] | None:
        """`(request_line, status)` for either known uvicorn arg shape, or
        `None` for any other shape, which is then left untouched."""
        if len(args) == 5:
            _client, method, full_path, _http_version, status = args
            return f"{method} {full_path}", status
        if len(args) == 3:
            _client, request_line, status = args
            if isinstance(request_line, str) and " HTTP/" in request_line:
                request_line = request_line.rsplit(" HTTP/", 1)[0]
            return request_line, status
        return None

    def filter(self, record: logging.LogRecord) -> bool:
        # Always keeps the record: this filter only rewrites, it never drops.
        compact = self._compact_args(record.args) if isinstance(record.args, tuple) else None
        if compact is not None:
            record.name = "access"
            record.msg = "%s %s"
            record.args = compact
        return True


_UVICORN_ACCESS_FILTER = _UvicornAccessFilter()


class _AccessFieldsFilter(logging.Filter):
    """Ensure the access-log extras exist on every record passing through the
    access handler, so format-string references like %(client_ip)s never raise
    a KeyError on non-middleware records (e.g. health-probe lines emitted
    before the middleware runs). Renders missing/None values as a dash.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        for field in ("client_ip", "user_agent", "response_bytes"):
            value = getattr(record, field, None)
            setattr(record, field, value if value is not None else "-")
        return True


_ACCESS_FIELDS_FILTER = _AccessFieldsFilter()


def _make_handler() -> logging.Handler:
    """Build a handler matching the configured LOG_FORMAT.

    - "rich"  — coloured terminal output (dev). RichHandler renders timestamps
                and the level column itself; formatter only adds name and
                correlation_id.
    - "json"  — structured single-line JSON for log aggregators.
    - "plain" — same layout as rich but ANSI-free, written via StreamHandler.
                Useful in containers where you want human-readable text without
                colour escapes muddling kubectl logs / log viewers.
    """
    settings = Settings()
    if settings.LOG_FORMAT == "json":
        handler: logging.Handler = logging.StreamHandler()
        handler.setFormatter(
            jsonlogger.JsonFormatter(
                "%(asctime)s %(name)s %(levelname)s %(correlation_id)s %(message)s",
            ),
        )
    elif settings.LOG_FORMAT == "plain":
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)-5s %(name)s | %(correlation_id)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            ),
        )
    else:
        handler = RichHandler(
            rich_tracebacks=True,
            show_time=True,
            show_path=False,
            markup=False,
            omit_repeated_times=False,
        )
        handler.setFormatter(
            logging.Formatter("%(name)s | %(correlation_id)s | %(message)s"),
        )
    handler.addFilter(_CORRELATION_FILTER)
    return handler


def _make_access_handler() -> logging.Handler:
    """Dedicated handler for the `access` logger.

    "rich" / "plain" drop the level + logger-name columns (every line is INFO
    from a logger called `access`, so both are noise). "json" reuses the main
    handler — the access middleware adds structured fields via `extra={}`.
    """
    settings = Settings()
    if settings.LOG_FORMAT == "json":
        return _make_handler()
    if settings.LOG_FORMAT == "plain":
        handler: logging.Handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(correlation_id)s | %(message)s | "
                "ip=%(client_ip)s ua=%(user_agent)s bytes=%(response_bytes)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            ),
        )
    else:
        handler = RichHandler(
            rich_tracebacks=False,
            show_time=True,
            show_path=False,
            show_level=False,
            markup=False,
            omit_repeated_times=False,
        )
        handler.setFormatter(logging.Formatter("%(correlation_id)s | %(message)s"))
    handler.addFilter(_CORRELATION_FILTER)
    handler.addFilter(_ACCESS_FIELDS_FILTER)
    return handler


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.handlers = [_make_access_handler() if name == "access" else _make_handler()]
    return logger


def configure_logging() -> None:
    """Apply project-wide logging configuration. Called once from the
    FastAPI lifespan on startup.

    - Routes uvicorn's own loggers through the shared handler so error lines
      use the same format (including correlation_id).
    - Silences uvicorn.access; the AccessLogMiddleware emits richer lines
      (method, path, status, duration) instead.
    - Raises the threshold on noisy third-party loggers (SQLAlchemy, httpx,
      python-keycloak) so they don't drown the terminal in INFO chatter.
    """
    for name in _UVICORN_LOGGERS:
        uv_logger = logging.getLogger(name)
        handler = _make_handler()
        if name == "uvicorn.access":
            # Keep the filter installed as a backstop in case uvicorn.access
            # gets re-enabled at INFO; the AccessLogMiddleware is the primary
            # access log.
            handler.addFilter(_UVICORN_ACCESS_FILTER)
            uv_logger.setLevel(logging.WARNING)
        uv_logger.handlers = [handler]
        uv_logger.propagate = False

    for name in _NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)

    access_logger = logging.getLogger("access")
    access_logger.setLevel(logging.INFO)
    access_logger.handlers = [_make_access_handler()]
    access_logger.propagate = False
