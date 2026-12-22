from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Instructions to a browser only; they change no response body, and non-browser
# clients (other systems on the aanleverapi, Nuxt SSR, curl) ignore them. The
# website sets its own; on prd the gateway adds only HSTS to API responses.
# A header a route sets itself wins: /api/media has its own sandbox CSP.
_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
_CSP = "default-src 'none'; frame-ancestors 'none'"

# Swagger UI, its OAuth2 login redirect and ReDoc load their scripts from a CDN
# or run an inline script; a strict CSP would leave them blank. They keep the
# other headers.
_DOCS_PAGES = ("/api-docs", "/redoc", "/docs/oauth2-redirect")


def _is_docs_page(path: str) -> bool:
    return any(path.endswith(page) or f"{page}/" in path for page in _DOCS_PAGES)


class SecurityHeadersMiddleware:
    """Pure ASGI, so streamed responses (the assistant's SSE) are not buffered."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        with_csp = not _is_docs_page(scope["path"])

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in _HEADERS.items():
                    headers.setdefault(name, value)
                if with_csp:
                    headers.setdefault("Content-Security-Policy", _CSP)
            await send(message)

        await self.app(scope, receive, send_with_headers)
