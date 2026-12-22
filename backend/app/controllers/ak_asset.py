"""CMS operations on AK media assets."""

from __future__ import annotations

import hashlib
import posixpath
import re
import unicodedata

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app import schemas
from app.crud.ak_page import AkPageRepository
from app.crud.ar_content import ArContentRepository
from app.domain.errors import EntityNotFoundError, EntityValidationError
from app.infrastructure.malware import Scanner
from app.infrastructure.storage import ObjectStorage, ObjectStorageError, StoredObject
from app.services import ak_asset as asset_service
from app.services.pdf_check import PdfReport, check_pdf
from app.utils.logger import get_logger

logger = get_logger(__name__)

_UNSAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_CONFIRM_CHECK = (
    "Bevestig dat je de pdf zelf hebt gecontroleerd op toegankelijkheid "
    "(leesvolgorde, koppen, tabellen, contrast)."
)


def _safe_filename(filename: str, fallback: str = "afbeelding") -> str:
    """Basename only -- an upload must not be able to steer where it lands."""
    base = posixpath.basename(filename.replace("\\", "/")).strip()
    normalised = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode("ascii")
    cleaned = _UNSAFE_FILENAME_RE.sub("-", normalised).strip("-.")

    return cleaned or fallback


def _to_out(asset: schemas.AkAssetDB) -> schemas.AkAssetOut:
    return schemas.AkAssetOut(
        **asset.model_dump(),
        url=asset_service.public_url_for(asset.storage_key),
    )


def list_assets(db: Session, *, needs_attention_only: bool = False) -> list[schemas.AkAssetOut]:
    repo = AkPageRepository(db)

    return [_to_out(asset) for asset in repo.get_assets(needs_attention_only=needs_attention_only)]


def upload_asset(
    db: Session,
    storage: ObjectStorage,
    scanner: Scanner,
    *,
    filename: str,
    body: bytes,
    declared_mime_type: str | None,
    alt_text: str | None,
    is_decorative: bool,
    uploaded_by: str | None,
    title: str | None = None,
    a11y_confirmed: bool = False,
) -> schemas.AkAssetOut:
    """Validate, scan, sanitise, store, and record one uploaded file."""
    mime_type = asset_service.validate_upload(body, declared_mime_type=declared_mime_type)
    is_document = asset_service.is_document(mime_type)

    page_count = None
    if is_document:
        content_sha256, report = _vet_pdf(
            AkPageRepository(db), scanner, body, a11y_confirmed=a11y_confirmed
        )
        title = (title or "").strip() or report.title
        page_count = report.page_count
        alt_text, is_decorative = None, False
    else:
        # Scan what the editor actually sent, before sanitisation rewrites it.
        _require_clean(scanner, body)
        content_sha256 = hashlib.sha256(body).hexdigest()
        title = None

    stored_body = asset_service.prepare_asset_bytes(body, mime_type)
    width, height = asset_service.read_image_dimensions(stored_body, mime_type)

    safe_name = _safe_filename(filename, "document" if is_document else "afbeelding")
    storage_key = _unique_upload_key(db, safe_name, mime_type)

    try:
        storage.put(storage_key, stored_body, mime_type=mime_type)
    except ObjectStorageError as e:
        logger.error("Upload of %r failed: %s", storage_key, e)
        raise

    repo = AkPageRepository(db)
    asset = repo.add_asset(
        schemas.AkAssetIn(
            storage_key=storage_key,
            original_path=safe_name,
            filename=safe_name,
            mime_type=mime_type,
            width=width,
            height=height,
            byte_size=len(stored_body),
            alt_text=alt_text or None,
            is_decorative=is_decorative,
            alt_text_needs_review=(
                False
                if is_decorative or is_document
                else asset_service.alt_text_needs_review(alt_text)
            ),
            uploaded_by=uploaded_by,
            title=title,
            page_count=page_count,
            a11y_confirmed_by=uploaded_by if is_document else None,
            content_sha256=content_sha256,
        )
    )
    db.commit()

    return _to_out(asset)


def _vet_pdf(
    repo: AkPageRepository,
    scanner: Scanner,
    body: bytes,
    *,
    a11y_confirmed: bool,
    unchanged_from: str | None = None,
) -> tuple[str, PdfReport]:
    """The gate every PDF passes, on upload and on replace: the editor's
    accessibility confirmation, no duplicate, the malware scan and the PDF
    check. Returns the fingerprint and the check's report.
    """
    if not a11y_confirmed:
        raise EntityValidationError(_CONFIRM_CHECK)

    content_sha256 = hashlib.sha256(body).hexdigest()
    if content_sha256 == unchanged_from:
        raise EntityValidationError("Dit is dezelfde pdf; er is niets vervangen.")
    _refuse_duplicate(repo, content_sha256)

    _require_clean(scanner, body)
    return content_sha256, check_pdf(body)


def _require_clean(scanner: Scanner, body: bytes) -> None:
    scan = scanner.scan(body)
    if not scan.clean:
        raise EntityValidationError(scan.detail)


def _refuse_duplicate(repo: AkPageRepository, content_sha256: str) -> None:
    existing = repo.get_asset_by_sha256(content_sha256, asset_service.MIME_PDF)
    if existing is None:
        return
    name = existing.title or existing.filename
    raise HTTPException(
        status.HTTP_409_CONFLICT,
        detail={
            "message": f"Deze pdf staat er al als '{name}'.",
            "existing_asset": _to_out(existing).model_dump(mode="json"),
        },
    )


def replace_asset_file(
    db: Session,
    storage: ObjectStorage,
    scanner: Scanner,
    asset_id: int,
    *,
    body: bytes,
    declared_mime_type: str | None,
    title: str | None,
    a11y_confirmed: bool,
    replaced_by: str | None,
) -> schemas.AkAssetOut:
    """Put a new version of a PDF under the same key, so every link to it
    serves the new file. The new file passes the same gate as an upload,
    including the duplicate check; if it fails, the old version stays. The row
    is written before the object, so a database error leaves the old file
    untouched.
    """
    repo = AkPageRepository(db)
    asset = repo.get_asset(asset_id)
    if asset is None:
        raise EntityNotFoundError(f"Asset {asset_id} bestaat niet.")
    if not asset_service.is_document(asset.mime_type):
        raise EntityValidationError("Alleen een pdf kan vervangen worden.")

    mime_type = asset_service.validate_upload(body, declared_mime_type=declared_mime_type)
    if not asset_service.is_document(mime_type):
        raise EntityValidationError("De nieuwe versie moet ook een pdf zijn.")
    content_sha256, report = _vet_pdf(
        repo,
        scanner,
        body,
        a11y_confirmed=a11y_confirmed,
        unchanged_from=asset.content_sha256,
    )

    updated = repo.record_replaced_file(
        asset_id,
        byte_size=len(body),
        page_count=report.page_count,
        content_sha256=content_sha256,
        a11y_confirmed_by=replaced_by,
        title=(title or "").strip() or None,
    )
    if updated is None:  # pragma: no cover
        raise EntityNotFoundError(f"Asset {asset_id} bestaat niet.")

    try:
        storage.put(asset.storage_key, body, mime_type=mime_type)
    except ObjectStorageError as e:
        db.rollback()
        logger.error("Replacing %r failed: %s", asset.storage_key, e)
        raise
    db.commit()

    return _to_out(updated)


def _unique_upload_key(db: Session, safe_name: str, mime_type: str) -> str:
    """``uploads/<name><ext>``, with a counter if that key is taken."""
    repo = AkPageRepository(db)
    extension = asset_service.ALLOWED_ASSET_MIME_TYPES.get(mime_type, "")

    stem = safe_name
    for known in (*asset_service.ALLOWED_ASSET_MIME_TYPES.values(), ".jpeg"):
        if stem.lower().endswith(known):
            stem = stem[: -len(known)]
            break
    stem = stem or "afbeelding"

    candidate = f"uploads/{stem}{extension}"
    counter = 2
    while repo.get_asset_by_storage_key(candidate) is not None:
        candidate = f"uploads/{stem}-{counter}{extension}"
        counter += 1

    return candidate


def update_asset(db: Session, asset_id: int, item: schemas.AkAssetUpdatable) -> schemas.AkAssetOut:
    """Change alt text / decorative flag, or a PDF's title. Clears the review flag."""
    repo = AkPageRepository(db)
    existing = repo.get_asset(asset_id)
    if existing is None:
        raise EntityNotFoundError(f"Asset {asset_id} bestaat niet.")

    if asset_service.is_document(existing.mime_type):
        title = (item.title or "").strip()
        if not title:
            raise EntityValidationError("Een pdf heeft een titel nodig; die wordt de linktekst.")
        item = schemas.AkAssetUpdatable(alt_text=None, is_decorative=False, title=title)
    else:
        item = item.model_copy(update={"title": None})

    if item.is_decorative and item.alt_text:
        raise EntityValidationError(
            "Een decoratieve afbeelding heeft geen alt-tekst nodig; "
            "haal het vinkje weg of laat de alt-tekst leeg."
        )
    if (
        not asset_service.is_document(existing.mime_type)
        and not item.is_decorative
        and not (item.alt_text or "").strip()
    ):
        raise EntityValidationError(
            "Alt-tekst is verplicht, tenzij je de afbeelding als decoratief markeert."
        )

    updated = repo.update_asset(asset_id, item)
    if updated is None:
        raise EntityNotFoundError(f"Asset {asset_id} bestaat niet.")
    db.commit()

    return _to_out(updated)


def asset_usage(db: Session, asset_id: int) -> list[schemas.AkAssetUsage]:
    """The AR texts and AK pages whose live or newest version links to this asset."""
    asset = AkPageRepository(db).get_asset(asset_id)
    if asset is None:
        raise EntityNotFoundError(f"Asset {asset_id} bestaat niet.")

    url = asset_service.public_url_for(asset.storage_key)
    usages = [
        schemas.AkAssetUsage(
            kind="ar", id=field_id, label=f"{group_key} → {field_key}", published=published
        )
        for field_id, group_key, field_key, published in ArContentRepository(
            db
        ).find_fields_linking_to(url)
    ]
    usages += [
        schemas.AkAssetUsage(kind="ak", id=page_id, label=title, published=published)
        for page_id, title, published in AkPageRepository(db).find_pages_linking_to(url)
    ]
    return usages


def delete_asset(db: Session, storage: ObjectStorage, asset_id: int) -> None:
    """Remove the row, then the object -- a leftover object is harmless, a row
    pointing at nothing is a broken image.
    """
    repo = AkPageRepository(db)
    asset = repo.get_asset(asset_id)
    if asset is None:
        raise EntityNotFoundError(f"Asset {asset_id} bestaat niet.")

    repo.delete_asset(asset_id)
    db.commit()

    try:
        storage.delete(asset.storage_key)
    except ObjectStorageError as e:
        logger.warning(
            "Asset row %d deleted but object %r remains: %s", asset_id, asset.storage_key, e
        )


def find_asset(db: Session, storage_key: str) -> schemas.AkAssetDB:
    """The registered asset under ``storage_key``: only those are served."""
    asset = AkPageRepository(db).get_asset_by_storage_key(storage_key)
    if asset is None:
        raise EntityNotFoundError("Afbeelding niet gevonden.")
    return asset


def read_asset(storage: ObjectStorage, asset: schemas.AkAssetDB) -> StoredObject:
    """Fetch one registered asset's bytes."""
    stored = storage.get(asset.storage_key)

    return StoredObject(
        key=stored.key,
        body=stored.body,
        mime_type=asset.mime_type,
        byte_size=stored.byte_size,
    )
