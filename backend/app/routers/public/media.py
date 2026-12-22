"""Public read route for AK media.

Streamed through the backend rather than from presigned bucket URLs, so images
stay same-origin and the frontend's ``img-src 'self'`` CSP needs no widening.
"""

import hashlib
import posixpath
import re
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy.orm import Session

from app import controllers
from app.domain.errors import EntityNotFoundError
from app.infrastructure.storage import (
    ObjectNotFoundError,
    ObjectStorage,
    ObjectStorageError,
    get_object_storage,
)
from app.middleware.middleware import get_db
from app.services.ak_asset import MIME_PDF
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter()

# Images are immutable: a change produces a new storage key. A PDF can be
# replaced under the same key, so it is revalidated after five minutes.
_IMAGE_CACHE_CONTROL = "public, max-age=604800, immutable"
_PDF_CACHE_CONTROL = "public, max-age=300, must-revalidate"


@router.get(
    "/media/{storage_key:path}",
    responses={
        200: {
            "content": {"image/*": {}, "application/pdf": {}},
            "description": "The image or PDF bytes",
        },
        404: {"description": "No such asset"},
        503: {"description": "Object storage unavailable"},
    },
)
def get_media(
    storage_key: str,
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    """One asset's bytes by storage key."""
    try:
        asset = controllers.ak_asset.find_asset(db, storage_key)
    except EntityNotFoundError:
        raise HTTPException(status_code=404, detail="Afbeelding niet gevonden.")

    is_pdf = asset.mime_type == MIME_PDF
    if is_pdf and asset.content_sha256 and _matches(if_none_match, asset.content_sha256):
        return _not_modified(asset.content_sha256)

    try:
        stored = controllers.ak_asset.read_asset(storage, asset)
    except ObjectNotFoundError:
        # Registered but absent from the bucket: a real inconsistency.
        logger.error("Asset %r is registered but missing from object storage", storage_key)
        raise HTTPException(status_code=404, detail="Afbeelding niet gevonden.")
    except ObjectStorageError as e:
        logger.error("Object storage unavailable while reading %r: %s", storage_key, e)
        raise HTTPException(status_code=503, detail="Mediaopslag is niet beschikbaar.")

    if is_pdf:
        digest = asset.content_sha256 or hashlib.sha256(stored.body).hexdigest()
        if _matches(if_none_match, digest):
            return _not_modified(digest)
        etag = f'"{digest}"'
        headers = {
            "Cache-Control": _PDF_CACHE_CONTROL,
            "ETag": etag,
            "Content-Disposition": _inline_disposition(storage_key),
            # No `sandbox`: Chrome refuses to show a sandboxed PDF. Active
            # content is refused at upload instead (services/pdf_check.py).
            "Content-Security-Policy": "default-src 'none'; frame-ancestors 'self'",
        }
    else:
        headers = {
            "Cache-Control": _IMAGE_CACHE_CONTROL,
            # Makes a stored SVG inert even if sanitise_svg() missed something.
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
        }

    return Response(
        content=stored.body,
        media_type=stored.mime_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            **headers,
        },
    )


def _matches(if_none_match: str | None, digest: str) -> bool:
    return if_none_match is not None and f'"{digest}"' in if_none_match


def _not_modified(digest: str) -> Response:
    return Response(
        status_code=304, headers={"ETag": f'"{digest}"', "Cache-Control": _PDF_CACHE_CONTROL}
    )


def _inline_disposition(storage_key: str) -> str:
    name = posixpath.basename(storage_key)
    ascii_name = re.sub(r"[^A-Za-z0-9._-]", "_", name) or "document.pdf"
    return f"inline; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name, safe='')}"
