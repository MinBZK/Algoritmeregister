import json
import re

from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from app import routers
from app.domain.errors import (
    AuthenticationError,
    DomainError,
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
    PermissionDeniedError,
    RateLimitError,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Map domain errors to HTTP status codes
_DOMAIN_ERROR_STATUS: dict[type[DomainError], int] = {
    EntityNotFoundError: 404,
    EntityConflictError: 409,
    EntityValidationError: 422,
    AuthenticationError: 401,
    PermissionDeniedError: 403,
    RateLimitError: 429,
}

api = FastAPI(
    docs_url="/api-docs",
    title="Algoritmeregister aanlevering API",
    swagger_ui_parameters={
        "displayRequestDuration": True,
        "defaultModelsExpandDepth": -1,
    },
)

router = APIRouter()

api.include_router(routers.downloads.router)
api.include_router(routers.organisation_details.router)
api.include_router(routers.organisation.router)
api.include_router(routers.algoritme.router)
api.include_router(routers.c3po.router)
api.include_router(routers.templates.router)
api.include_router(routers.user.router)
api.include_router(routers.broken_links.router)
api.include_router(routers.national_organisations.router)
api.include_router(routers.aggregations.router)
api.include_router(routers.cms.router)

# Includes fastapi instances in routers folders dynamically.
version_pattern = re.compile(r"v\d_\d[a-z]?")
file_names = [item for item in dir(routers) if version_pattern.match(item)]
for f in file_names:
    file = getattr(routers, f)
    mount_router = file.api
    api.mount(f"/{f}", mount_router)


@api.exception_handler(DomainError)
async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
    status_code = _DOMAIN_ERROR_STATUS.get(type(exc), 500)
    return JSONResponse(
        status_code=status_code,
        content={"detail": exc.message},
    )


@api.exception_handler(json.JSONDecodeError)
async def json_decode_error_handler(request: Request, exc: json.JSONDecodeError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": "Invalid JSON format."})


@api.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
    # A NUL byte in a string input (``?groups=%00``, ``{"searchtext":"\u0000"}``)
    # reaches psycopg2 during parameter binding and raises a bare ValueError
    # ("A string literal cannot contain NUL (0x00) characters"), which SQLAlchemy
    # re-raises -- an unhandled 500 on every string parameter that hits the DB.
    # It is attacker input, not a server fault, so answer 422. Any other
    # ValueError is re-raised unchanged, so genuine server faults stay 500.
    message = str(exc)
    if "cannot contain NUL" in message or "0x00" in message:
        return JSONResponse(status_code=422, content={"detail": "Invalid input."})
    raise exc


@api.middleware("http")
async def redirect_legacy_aanleverapi(request, call_next):
    """
    Dynamically redirect valid API calls with an extra zero to the corresponding new version.
    """
    version_mapping = {f"{version}_0": version for version in file_names}
    request_url = request.url.path
    if not request_url.startswith("/aanleverapi"):
        response = await call_next(request)
        return response

    request_api_version = request_url.split("/")[2]
    if request_api_version not in version_mapping:
        response = await call_next(request)
        return response

    new_url = request_url.replace(request_api_version, version_mapping[request_api_version])
    response = RedirectResponse(url=new_url)
    return response


api.add_middleware(CorrelationIdMiddleware)
