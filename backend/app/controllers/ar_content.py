"""CMS operations on AR static content (brok 4.4).

Same split as ``ak_page.py``: a save appends a revision and changes nothing
for visitors, a publish moves ``ar_content_field.published_revision_id``. See
the internal design notes, "Scoping 4.4" for the full design.

Dutch-only (``nl``) so the
overview, the group/field CRUD below, and ``get_published_content_tree()``
(crud layer) only ever touch/return ``language == "nl"`` rows.
"""

from collections.abc import Sequence

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy.orm import Session

from app import schemas
from app.crud.ar_content import ArContentRepository
from app.domain.ar_content import AR_CONTENT_ALLOWED_TAGS, AR_CONTENT_SAFE_ATTRS
from app.services.rag.indexer import index_ar_content, schedule
from app.utils.html import quill_lists_to_semantic, sanitize_html, strip_html

_LANGUAGE = "nl"


_ERR_FIELD_NOT_FOUND = "AR_FIELD_NOT_FOUND"
_ERR_GROUP_NOT_FOUND = "AR_GROUP_NOT_FOUND"


def _sanitize(body: str, is_html: bool) -> str:
    if is_html:
        return sanitize_html(
            quill_lists_to_semantic(body), AR_CONTENT_ALLOWED_TAGS, AR_CONTENT_SAFE_ATTRS
        )
    return strip_html(body)


def _build_field_for_editing(
    repo: ArContentRepository, field: schemas.ArContentFieldDB, group: schemas.ArContentGroupDB
) -> schemas.ArContentFieldForEditing:
    latest = repo.get_latest_revision(field.id)
    published_number: int | None = None
    if field.published_revision_id is not None:
        published = repo.get_revision_by_id(field.published_revision_id)
        published_number = published.revision_number if published else None

    return schemas.ArContentFieldForEditing(
        id=field.id,
        group_id=group.id,
        group_key=group.group_key,
        field_key=field.field_key,
        language=field.language,
        is_html=field.is_html,
        latest_revision=latest,
        published_revision_id=field.published_revision_id,
        published_revision_number=published_number,
    )


def get_overview(db: Session) -> list[schemas.ArContentOverviewRow]:
    return ArContentRepository(db).get_overview()


def get_published_content_tree(
    db: Session,
    groups: Sequence[str] | None = None,
    exclude_groups: Sequence[str] | None = None,
) -> dict[str, dict[str, dict[str, str]]]:
    """CMS-authored static-content JSON -- serves
    ``GET /api/static-content`` in ``routers/public/static_content.py``.
    """
    return ArContentRepository(db).get_published_content_tree(
        groups=groups, exclude_groups=exclude_groups
    )


def get_field_for_editing(db: Session, field_id: int) -> schemas.ArContentFieldForEditing:
    repo = ArContentRepository(db)
    field = repo.get_field_by_id(field_id)
    if field is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_FIELD_NOT_FOUND)
    group = repo.get_group(field.group_id)
    if group is None:  # pragma: no cover - FK guarantees this exists
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_GROUP_NOT_FOUND)
    return _build_field_for_editing(repo, field, group)


def list_revisions(db: Session, field_id: int) -> list[schemas.ArContentRevisionSummary]:
    repo = ArContentRepository(db)
    if repo.get_field_by_id(field_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_FIELD_NOT_FOUND)
    return repo.list_revisions(field_id)


def get_revision(db: Session, field_id: int, revision_id: int) -> schemas.ArContentRevisionDB:
    repo = ArContentRepository(db)
    if repo.get_field_by_id(field_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_FIELD_NOT_FOUND)
    revision = repo.get_revision_by_id(revision_id)
    if revision is None or revision.field_id != field_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "AR_REVISION_NOT_FOUND")
    return revision


def save_revision(
    db: Session,
    field_id: int,
    item: schemas.ArContentRevisionSaveIn,
    edited_by: str | None = None,
) -> schemas.ArContentFieldForEditing:
    """Append a draft revision.

    ``base_revision_number`` is the same optimistic-locking check as AK's
    ``save_revision``: two editors on the same field would otherwise both
    save happily, and the second save would bury the first without either
    of them noticing.
    """
    repo = ArContentRepository(db)
    field = repo.get_field_by_id(field_id)
    if field is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_FIELD_NOT_FOUND)
    group = repo.get_group(field.group_id)
    if group is None:  # pragma: no cover - FK guarantees this exists
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_GROUP_NOT_FOUND)

    current = repo.get_latest_revision(field_id)
    current_number = current.revision_number if current else 0
    if current_number != item.base_revision_number:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"AR_REVISION_CONFLICT: field is at revision {current_number}, "
            f"you started from {item.base_revision_number}",
        )

    sanitized = _sanitize(item.body, field.is_html)
    repo.add_revision(field_id, sanitized, edited_by=edited_by)
    db.commit()

    field = repo.get_field_by_id(field_id)
    if field is None:  # pragma: no cover - just written above
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_FIELD_NOT_FOUND)
    return _build_field_for_editing(repo, field, group)


def publish_revision(
    db: Session,
    field_id: int,
    item: schemas.ArContentPublishIn,
    edited_by: str | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> schemas.ArContentFieldForEditing:
    """Point the field at the chosen revision.

    Publishing anything other than the current latest revision clones it
    into a new latest revision first — same rollback-safety as
    ``ak_page.publish_revision()``, so the editor never keeps showing a
    newer draft after rolling back to an older one, see
    the internal design notes, "Scoping 4.4".
    """
    repo = ArContentRepository(db)
    field = repo.get_field_by_id(field_id)
    if field is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_FIELD_NOT_FOUND)
    group = repo.get_group(field.group_id)
    if group is None:  # pragma: no cover - FK guarantees this exists
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_GROUP_NOT_FOUND)

    revision = repo.get_revision_by_id(item.revision_id)
    if revision is None or revision.field_id != field_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "AR_REVISION_NOT_FOUND")

    latest = repo.get_latest_revision(field_id)
    target = revision
    if latest is not None and revision.id != latest.id:
        target = repo.add_revision(field_id, revision.body, edited_by=edited_by)

    repo.publish_revision(field_id, target.id)
    db.commit()

    field = repo.get_field_by_id(field_id)
    if field is None:  # pragma: no cover - just published above
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_FIELD_NOT_FOUND)
    schedule(background_tasks, index_ar_content, group.group_key)
    return _build_field_for_editing(repo, field, group)


# -- Groep- en veldbeheer (brok 4.4, Stap 5b) ---------------------------------


def create_group(db: Session, item: schemas.ArContentGroupCreateIn) -> schemas.ArContentGroupDB:
    repo = ArContentRepository(db)
    if repo.get_group_by_key(item.group_key) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"AR_GROUP_KEY_TAKEN: '{item.group_key}' already exists"
        )
    group = repo.add(
        schemas.ArContentGroupIn(group_key=item.group_key, description=item.description)
    )
    db.commit()
    return group


def update_group(
    db: Session, group_id: int, item: schemas.ArContentGroupUpdateIn
) -> schemas.ArContentGroupDB:
    repo = ArContentRepository(db)
    group = repo.update_group(group_id, item.description)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_GROUP_NOT_FOUND)
    db.commit()
    return group


def delete_group(db: Session, group_id: int) -> None:
    repo = ArContentRepository(db)
    if repo.get_group(group_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_GROUP_NOT_FOUND)

    field_count = repo.count_fields_for_group(group_id)
    if field_count > 0:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"AR_GROUP_HAS_FIELDS: {field_count} field(s) still belong to this group",
        )

    repo.delete_group(group_id)
    db.commit()


def create_field(
    db: Session,
    group_id: int,
    item: schemas.ArContentFieldCreateIn,
    edited_by: str | None = None,
) -> schemas.ArContentFieldForEditing:
    """Creates a field and immediately publishes its first revision — unlike
    an AK page, there is no "exists but not published yet" state that makes
    sense for a field a `p('...')` call site is already reading.
    """
    repo = ArContentRepository(db)
    group = repo.get_group(group_id)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_GROUP_NOT_FOUND)

    if repo.get_field(group_id, item.field_key, _LANGUAGE) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"AR_FIELD_KEY_TAKEN: '{item.field_key}' already exists in this group",
        )

    field = repo.add_field(
        schemas.ArContentFieldIn(
            group_id=group_id, field_key=item.field_key, language=_LANGUAGE, is_html=item.is_html
        )
    )
    sanitized = _sanitize(item.body, item.is_html)
    revision = repo.add_revision(field.id, sanitized, edited_by=edited_by)
    repo.publish_revision(field.id, revision.id)
    db.commit()

    field = repo.get_field_by_id(field.id)
    if field is None:  # pragma: no cover - just created above
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_FIELD_NOT_FOUND)
    return _build_field_for_editing(repo, field, group)


def delete_field(db: Session, field_id: int) -> None:
    repo = ArContentRepository(db)
    if repo.get_field_by_id(field_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_FIELD_NOT_FOUND)
    repo.delete_field(field_id)
    db.commit()
