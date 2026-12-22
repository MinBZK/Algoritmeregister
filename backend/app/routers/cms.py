from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app import controllers, schemas
from app.domain.ak_content import AkPageType, AkTaxonomyType
from app.infrastructure.malware import Scanner, get_malware_scanner
from app.infrastructure.storage import ObjectStorage, ObjectStorageError, get_object_storage
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.middleware.authorisation.schemas import Role
from app.middleware.keycloak_authenticator import get_current_user
from app.middleware.middleware import get_db
from app.services import ak_asset as ak_asset_service
from app.services.keycloak.schemas import KeycloakUser
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(
    tags=["CMS"],
    dependencies=[Depends(Authoriser(AuthType.RoleOnly, role=Role.ContentEditor))],
)

AK_PAGE_PATH = "/cms/ak/pages/{page_id}"


@router.get("/cms/ak/pages")
def get_ak_pages(db: Session = Depends(get_db)) -> list[schemas.AkPageCmsTreeNode]:
    """The page tree as an editor needs it: flat, including unpublished pages,
    titled from the latest revision rather than the published one.
    """
    return controllers.ak_page.get_cms_tree(db)


@router.get(AK_PAGE_PATH)
def get_ak_page(page_id: int, db: Session = Depends(get_db)) -> schemas.AkPageForEditing:
    return controllers.ak_page.get_page_for_editing(db, page_id)


@router.put(AK_PAGE_PATH)
def update_ak_page(
    page_id: int,
    page: schemas.AkPageMetadataIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> schemas.AkPageDB:
    """Metadata only. Renaming (``slug``) and moving are brok 4.5: both change
    ``path`` for the whole subtree and have to write redirects.
    """
    return controllers.ak_page.update_page_metadata(db, page_id, page, background_tasks)


@router.get("/cms/ak/taxonomy")
def get_ak_taxonomy(db: Session = Depends(get_db)) -> list[schemas.AkTaxonomyTermDB]:
    """Every taxonomy term, for the Classificatie card's multiselects."""
    return controllers.ak_page.get_taxonomy(db)


@router.get("/cms/ak/table-rows")
def get_ak_table_rows(
    page_type: AkPageType,
    taxonomy_type: AkTaxonomyType | None = None,
    taxonomy_value: str | None = None,
    relation_target_path: str | None = None,
    db: Session = Depends(get_db),
) -> list[schemas.AkRelatedPageOut]:
    """The rows a table block shows visitors, with the page ids the editor
    needs to open each row's own Metadata tab.
    """
    return controllers.ak_page.get_table_rows(
        db, page_type, taxonomy_type, taxonomy_value, relation_target_path
    )


@router.get("/cms/ak/tables")
def get_ak_tables(db: Session = Depends(get_db)) -> list[schemas.AkTableLocation]:
    """Every list table on a published page, with the rule that fills it."""
    return controllers.ak_page.get_tables(db)


@router.get(f"{AK_PAGE_PATH}/type-change-preview")
def preview_ak_page_type_change(
    page_id: int,
    page_type: schemas.ChangeablePageType,
    urn: str | None = None,
    db: Session = Depends(get_db),
) -> schemas.AkPageTypeChangePreview:
    return controllers.ak_page.preview_type_change(db, page_id, page_type, form_urn=urn)


@router.put(f"{AK_PAGE_PATH}/type")
def change_ak_page_type(
    page_id: int,
    item: schemas.AkPageTypeIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> schemas.AkPageTypeChangePreview:
    """Change what kind of page this is. Live at once: tables follow the type."""
    return controllers.ak_page.change_page_type(db, page_id, item, background_tasks)


@router.get("/cms/ak/urn-codes")
def get_ak_urn_codes(
    page_type: Literal[AkPageType.VEREISTE, AkPageType.MAATREGEL],
    db: Session = Depends(get_db),
) -> list[schemas.AkUrnCodeOut]:
    """The urn prefixes for the Code (URN) field's picker, with the next free urn each."""
    return controllers.ak_page.get_urn_codes(db, page_type)


@router.get(f"{AK_PAGE_PATH}/related")
def get_ak_page_related_rows(
    page_id: int, relation_type: AkPageType, db: Session = Depends(get_db)
) -> list[schemas.AkRelatedPageOut]:
    return controllers.ak_page.get_related_rows(db, page_id, relation_type)


@router.get(f"{AK_PAGE_PATH}/classification")
def get_ak_page_classification(
    page_id: int, db: Session = Depends(get_db)
) -> schemas.AkPageClassification:
    return controllers.ak_page.get_classification(db, page_id)


@router.put(f"{AK_PAGE_PATH}/terms")
def update_ak_page_terms(
    page_id: int, terms: schemas.AkPageTermsIn, db: Session = Depends(get_db)
) -> schemas.AkPageClassification:
    """Replace the page's terms. Not revisioned: the tables show it at once."""
    return controllers.ak_page.update_terms(db, page_id, terms)


@router.put(f"{AK_PAGE_PATH}/relations")
def update_ak_page_relations(
    page_id: int, relations: schemas.AkPageRelationsIn, db: Session = Depends(get_db)
) -> schemas.AkPageClassification:
    """Replace the pages of one type this page points at."""
    return controllers.ak_page.update_relations(db, page_id, relations)


@router.get("/cms/ak/glossary")
def get_ak_glossary_terms(db: Session = Depends(get_db)) -> list[schemas.AkGlossaryTermDB]:
    return controllers.ak_page.list_glossary_terms(db)


@router.post("/cms/ak/glossary", status_code=201)
def create_ak_glossary_term(
    term: schemas.AkGlossaryTermSaveIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> schemas.AkGlossaryTermDB:
    """409 when the term already exists."""
    return controllers.ak_page.create_glossary_term(db, term, background_tasks)


@router.put("/cms/ak/glossary/{term_id}")
def update_ak_glossary_term(
    term_id: int,
    term: schemas.AkGlossaryTermSaveIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> schemas.AkGlossaryTermDB:
    """The tooltips in page text are baked into ``body_html``; the pages
    that mention the old or new term are re-rendered in the background.
    """
    return controllers.ak_page.update_glossary_term(db, term_id, term, background_tasks)


@router.delete("/cms/ak/glossary/{term_id}", status_code=204)
def delete_ak_glossary_term(
    term_id: int, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
) -> None:
    controllers.ak_page.delete_glossary_term(db, term_id, background_tasks)


@router.get("/cms/ak/pages/{page_id}/revisions")
def get_ak_page_revisions(
    page_id: int, db: Session = Depends(get_db)
) -> list[schemas.AkPageRevisionSummary]:
    return controllers.ak_page.list_revisions(db, page_id)


@router.get("/cms/ak/pages/{page_id}/revisions/{revision_id}")
def get_ak_page_revision(
    page_id: int, revision_id: int, db: Session = Depends(get_db)
) -> schemas.AkPageRevisionDB:
    """Full content of one past revision -- for the Revisies tab's "in concept
    ophalen" action, which loads it into the editor without publishing it.
    """
    return controllers.ak_page.get_revision(db, page_id, revision_id)


@router.post("/cms/ak/pages/{page_id}/revisions")
def save_ak_page_revision(
    page_id: int,
    revision: schemas.AkRevisionSaveIn,
    keycloak_user: Annotated[KeycloakUser, Depends(get_current_user)],
    db: Session = Depends(get_db),
) -> schemas.AkPageRevisionDB:
    """Save a draft. Visitors keep seeing the published revision until someone
    calls publish. Returns 409 when another editor saved in the meantime.

    ``edited_by`` is what separates an editor's revision from a migrated one
    (``import_algoritmekader``) in the history.
    """
    return controllers.ak_page.save_revision(
        db, page_id, revision, edited_by=keycloak_user.username
    )


@router.post("/cms/ak/pages/{page_id}/preview-link")
def create_ak_page_preview_link(
    page_id: int,
    body: schemas.AkPreviewLinkIn,
    keycloak_user: Annotated[KeycloakUser, Depends(get_current_user)],
    db: Session = Depends(get_db),
) -> schemas.PreviewUrl:
    """A short-lived public URL showing the editor's current (possibly unsaved)
    text in the real site layout. Nothing is saved or published.
    """
    return controllers.ak_page.create_preview_link(
        db, page_id, body, created_by=keycloak_user.username
    )


@router.post("/cms/ak/pages/{page_id}/publish")
def publish_ak_page(
    page_id: int,
    publish: schemas.AkPublishIn,
    keycloak_user: Annotated[KeycloakUser, Depends(get_current_user)],
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> schemas.AkPageForEditing:
    """Render the chosen revision and point the page at it -- immediately live.
    Publishing an older revision is how a rollback works: it also becomes the
    new latest draft, see ``publish_revision``'s docstring.
    """
    return controllers.ak_page.publish_revision(
        db, page_id, publish, background_tasks, edited_by=keycloak_user.username
    )


@router.get("/cms/ak/pages/{page_id}/unpublish-preview")
def preview_ak_page_unpublish(
    page_id: int, db: Session = Depends(get_db)
) -> schemas.AkPageUnpublishPreview:
    """How many live pages an unpublish would take offline, for the
    confirmation dialog.
    """
    return controllers.ak_page.get_unpublish_preview(db, page_id)


@router.post("/cms/ak/pages/{page_id}/unpublish")
def unpublish_ak_page(
    page_id: int, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
) -> schemas.AkPageUnpublishPreview:
    """Take a page and its whole subtree offline. Only the ``published_revision_id``
    pointer is cleared -- no revision is deleted, so republishing brings it back.
    """
    return controllers.ak_page.unpublish_page(db, page_id, background_tasks)


# -- Tree management (brok 4.5) ----------------------------------------------


@router.post("/cms/ak/pages")
def create_ak_page(
    page: schemas.AkPageCreateIn,
    keycloak_user: Annotated[KeycloakUser, Depends(get_current_user)],
    db: Session = Depends(get_db),
) -> schemas.AkPageForEditing:
    """Create a page under a chosen parent. Always unpublished to start with,
    so it appears in the CMS but not on the public site.
    """
    return controllers.ak_page.create_page(db, page, edited_by=keycloak_user.username)


@router.post("/cms/ak/pages/{page_id}/move")
def move_ak_page(
    page_id: int,
    move: schemas.AkPageMoveIn,
    db: Session = Depends(get_db),
) -> schemas.AkPageMoveResult:
    """Reparent and/or reposition a page, taking its whole subtree with it.
    Writes one redirect per changed path. 409 on a cycle or a slug collision.
    """
    return controllers.ak_page.move_page(db, page_id, move)


@router.post("/cms/ak/pages/{page_id}/rename")
def rename_ak_page(
    page_id: int,
    rename: schemas.AkPageRenameIn,
    db: Session = Depends(get_db),
) -> schemas.AkPageMoveResult:
    """Change the slug -- same path rewrite and redirects as a move."""
    return controllers.ak_page.rename_page(db, page_id, rename)


@router.post("/cms/ak/pages/reorder")
def reorder_ak_pages(
    reorder: schemas.AkPageReorderIn,
    db: Session = Depends(get_db),
) -> list[schemas.AkPageCmsTreeNode]:
    """Set the sibling order under one parent. Returns the whole tree so the
    client re-renders from server truth rather than its own optimistic guess.
    """
    return controllers.ak_page.reorder_pages(db, reorder)


@router.get("/cms/ak/pages/{page_id}/delete-preview")
def preview_ak_page_delete(
    page_id: int, db: Session = Depends(get_db)
) -> schemas.AkPageDeletePreview:
    """How many pages a delete would take with it, for the confirmation dialog."""
    return controllers.ak_page.get_delete_preview(db, page_id)


@router.delete(AK_PAGE_PATH)
def delete_ak_page(page_id: int, db: Session = Depends(get_db)) -> schemas.AkPageDeletePreview:
    """Delete a page and its whole subtree (ON DELETE CASCADE)."""
    return controllers.ak_page.delete_page(db, page_id)


@router.get("/cms/assets")
def get_assets(
    db: Session = Depends(get_db),
    needs_attention: bool = False,
) -> list[schemas.AkAssetOut]:
    """The media library, newest first. ``needs_attention=true`` filters to the
    editorial follow-up list.
    """
    return controllers.ak_asset.list_assets(db, needs_attention_only=needs_attention)


@router.post(
    "/cms/assets",
    status_code=201,
    responses={
        422: {"description": "Not a supported image, empty, or too large"},
        503: {"description": "Object storage unavailable"},
    },
)
def create_asset(
    keycloak_user: Annotated[KeycloakUser, Depends(get_current_user)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    scanner: Annotated[Scanner, Depends(get_malware_scanner)],
    file: UploadFile = File(...),
    alt_text: str | None = Form(default=None),
    is_decorative: bool = Form(default=False),
    title: str | None = Form(default=None),
    a11y_confirmed: bool = Form(default=False),
    db: Session = Depends(get_db),
) -> schemas.AkAssetOut:
    """Upload one image or PDF. The stored type comes from sniffing the bytes,
    not from the declared ``content_type``. A PDF also has to pass the
    accessibility and active-content check.
    """
    # Reject on the size the multipart parser already counted, before reading:
    # a plain read() pulled a huge upload into memory first. The read
    # is capped as well, one byte over, in case the size is unknown.
    if file.size is not None:
        ak_asset_service.check_asset_size(file.size)
    body = file.file.read(ak_asset_service.MAX_ASSET_BYTES + 1)
    try:
        return controllers.ak_asset.upload_asset(
            db,
            storage,
            scanner,
            filename=file.filename or "afbeelding",
            body=body,
            declared_mime_type=file.content_type,
            alt_text=alt_text,
            is_decorative=is_decorative,
            uploaded_by=keycloak_user.username,
            title=title,
            a11y_confirmed=a11y_confirmed,
        )
    except ObjectStorageError as e:
        logger.error("Asset upload failed: %s", e)
        raise HTTPException(status_code=503, detail="Mediaopslag is niet beschikbaar.")


@router.put(
    "/cms/assets/{asset_id}/file",
    responses={
        404: {"description": "No such asset"},
        422: {"description": "Not a PDF, not confirmed, unchanged, or refused by the check"},
        503: {"description": "Object storage unavailable"},
    },
)
def replace_asset_file(
    asset_id: int,
    keycloak_user: Annotated[KeycloakUser, Depends(get_current_user)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    scanner: Annotated[Scanner, Depends(get_malware_scanner)],
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    a11y_confirmed: bool = Form(default=False),
    db: Session = Depends(get_db),
) -> schemas.AkAssetOut:
    """New version of a PDF under the same address: every link to it now opens
    the new file. Only for PDFs.
    """
    if file.size is not None:
        ak_asset_service.check_asset_size(file.size)
    body = file.file.read(ak_asset_service.MAX_ASSET_BYTES + 1)
    try:
        return controllers.ak_asset.replace_asset_file(
            db,
            storage,
            scanner,
            asset_id,
            body=body,
            declared_mime_type=file.content_type,
            title=title,
            a11y_confirmed=a11y_confirmed,
            replaced_by=keycloak_user.username,
        )
    except ObjectStorageError as e:
        logger.error("Asset replace failed: %s", e)
        raise HTTPException(status_code=503, detail="Mediaopslag is niet beschikbaar.")


@router.put("/cms/assets/{asset_id}")
def update_asset(
    asset_id: int,
    asset: schemas.AkAssetUpdatable,
    db: Session = Depends(get_db),
) -> schemas.AkAssetOut:
    """Set alt text / decorative flag. Saving clears the follow-up flag."""
    return controllers.ak_asset.update_asset(db, asset_id, asset)


@router.delete("/cms/assets/{asset_id}", status_code=204)
def delete_asset(
    asset_id: int,
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    db: Session = Depends(get_db),
) -> None:
    """Remove an asset from the library and from object storage."""
    controllers.ak_asset.delete_asset(db, storage, asset_id)


@router.get("/cms/assets/constraints")
def get_asset_constraints() -> schemas.AkAssetConstraints:
    """What the upload form should enforce client-side."""
    return schemas.AkAssetConstraints(
        max_bytes=ak_asset_service.MAX_ASSET_BYTES,
        allowed_mime_types=sorted(ak_asset_service.ALLOWED_ASSET_MIME_TYPES),
    )


@router.get("/cms/assets/{asset_id}/usage")
def get_asset_usage(asset_id: int, db: Session = Depends(get_db)) -> list[schemas.AkAssetUsage]:
    """Where an asset is linked from, so an editor knows what a delete breaks."""
    return controllers.ak_asset.asset_usage(db, asset_id)


# -- AR static content (brok 4.4) --------------------------------------------
#
# v1 is Dutch-only -- see the internal design notes, "Scoping 4.4".


@router.get("/cms/ar/content")
def get_ar_overview(db: Session = Depends(get_db)) -> list[schemas.ArContentOverviewRow]:
    """Every (group, field) pair, nl-only, for the list screen."""
    return controllers.ar_content.get_overview(db)


@router.get("/cms/ar/content/{field_id}")
def get_ar_field(field_id: int, db: Session = Depends(get_db)) -> schemas.ArContentFieldForEditing:
    return controllers.ar_content.get_field_for_editing(db, field_id)


@router.get("/cms/ar/content/{field_id}/revisions")
def get_ar_field_revisions(
    field_id: int, db: Session = Depends(get_db)
) -> list[schemas.ArContentRevisionSummary]:
    return controllers.ar_content.list_revisions(db, field_id)


@router.get("/cms/ar/content/{field_id}/revisions/{revision_id}")
def get_ar_field_revision(
    field_id: int, revision_id: int, db: Session = Depends(get_db)
) -> schemas.ArContentRevisionDB:
    return controllers.ar_content.get_revision(db, field_id, revision_id)


@router.post("/cms/ar/content/{field_id}/revisions")
def save_ar_field_revision(
    field_id: int,
    revision: schemas.ArContentRevisionSaveIn,
    keycloak_user: Annotated[KeycloakUser, Depends(get_current_user)],
    db: Session = Depends(get_db),
) -> schemas.ArContentFieldForEditing:
    """Save a draft. Visitors keep seeing the published revision until someone
    calls publish. Returns 409 when another editor saved in the meantime.
    """
    return controllers.ar_content.save_revision(
        db, field_id, revision, edited_by=keycloak_user.username
    )


@router.post("/cms/ar/content/{field_id}/publish")
def publish_ar_field(
    field_id: int,
    publish: schemas.ArContentPublishIn,
    keycloak_user: Annotated[KeycloakUser, Depends(get_current_user)],
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> schemas.ArContentFieldForEditing:
    """Point the field at the chosen revision -- immediately live. Publishing
    an older revision is how a rollback works: it also becomes the new
    latest draft, see ``ar_content.publish_revision``'s docstring.
    """
    field = controllers.ar_content.publish_revision(
        db, field_id, publish, edited_by=keycloak_user.username, background_tasks=background_tasks
    )
    return field


@router.post("/cms/ar/content/groups")
def create_ar_group(
    group: schemas.ArContentGroupCreateIn, db: Session = Depends(get_db)
) -> schemas.ArContentGroupDB:
    return controllers.ar_content.create_group(db, group)


@router.put("/cms/ar/content/groups/{group_id}")
def update_ar_group(
    group_id: int, group: schemas.ArContentGroupUpdateIn, db: Session = Depends(get_db)
) -> schemas.ArContentGroupDB:
    """Description only -- ``group_key`` is not renameable, see
    ``ArContentGroupUpdateIn``'s docstring.
    """
    return controllers.ar_content.update_group(db, group_id, group)


@router.delete("/cms/ar/content/groups/{group_id}")
def delete_ar_group(group_id: int, db: Session = Depends(get_db)) -> None:
    """409 if the group still has fields -- a group is never implicitly
    emptied by deleting it.
    """
    return controllers.ar_content.delete_group(db, group_id)


@router.post("/cms/ar/content/groups/{group_id}/fields")
def create_ar_field(
    group_id: int,
    field: schemas.ArContentFieldCreateIn,
    keycloak_user: Annotated[KeycloakUser, Depends(get_current_user)],
    db: Session = Depends(get_db),
) -> schemas.ArContentFieldForEditing:
    created = controllers.ar_content.create_field(
        db, group_id, field, edited_by=keycloak_user.username
    )
    return created


@router.delete("/cms/ar/content/fields/{field_id}")
def delete_ar_field(field_id: int, db: Session = Depends(get_db)) -> None:
    controllers.ar_content.delete_field(db, field_id)
