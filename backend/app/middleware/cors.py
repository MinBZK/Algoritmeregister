from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

# CORS is a browser rule only; scripts, servers and Nuxt SSR ignore it. Deployed,
# every frontend calls the API on its own domain (window.location.origin), which
# needs no CORS at all. So the paths below allow only a local dev server on
# another port: the aanleverapi (logged-in), and the assistant and
# spellcheck, which spend paid LLM / WebSpellChecker credits. The rest of the
# public /api is open data and stays readable from any site.
RESTRICTED_PREFIXES = ("/aanleverapi", "/spellcheck", "/api/chat", "/ida/api")
LOCAL_DEV_ORIGIN = r"http://(localhost|127\.0\.0\.1)(:\d+)?"


def _is_restricted(path: str) -> bool:
    return any(path == prefix or path.startswith(f"{prefix}/") for prefix in RESTRICTED_PREFIXES)


class PathScopedCORSMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.open = CORSMiddleware(
            app, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
        )
        self.restricted = CORSMiddleware(
            app, allow_origin_regex=LOCAL_DEV_ORIGIN, allow_methods=["*"], allow_headers=["*"]
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        restricted = scope["type"] == "http" and _is_restricted(scope["path"])
        await (self.restricted if restricted else self.open)(scope, receive, send)
