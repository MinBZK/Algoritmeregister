"""CMS operations on Algoritmekader pages (brok 4.2/4.3).

Saving and publishing are deliberately separate: a save appends a revision and
changes nothing for visitors, a publish moves ``ak_page.published_revision_id``.
That split is the whole reason content lives on ``ak_page_revision`` rather than
on ``ak_page`` — see the internal design notes, "Laag 2".

Every write here also marks the page ``cms_owned``, which takes it out of the
markdown importer's hands for good.
"""

import datetime
import secrets
from collections.abc import Sequence

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy.orm import Session

from app import schemas
from app.core.settings import Settings
from app.crud.ak_page import AkPageRepository
from app.crud.rag_chunk import glossary_anchor
from app.domain.ak_content import (
    CLASSIFICATION_AXES,
    RELATION_TARGETS,
    URN_CODES,
    AkPageRedirectReason,
    AkPageType,
    AkTaxonomyType,
    derive_child_page_type,
    parse_list_blocks,
    split_urn,
    urn_in_use_message,
    wetgeving_from_urn,
)
from app.infrastructure.rendering.ak_markdown import render_ak_markdown
from app.services.ak_glossary_markup import glossary_snippet, run_glossary_refresh
from app.services.rag.indexer import deindex_pages, index_glossary, index_page, schedule
from app.utils.slug import slugify

# How deep the sidebar actually renders (frontend/app/layouts/algoritmekader.vue
# shows two levels). The data model allows any depth -- this is a presentation
# limit, so going past it is a warning to the editor, never a refusal.
_SIDEBAR_VISIBLE_DEPTH = 3

_ERR_PAGE_NOT_FOUND = "AK_PAGE_NOT_FOUND"
_ERR_GLOSSARY_NOT_FOUND = "AK_GLOSSARY_TERM_NOT_FOUND"
_ERR_NOT_CLASSIFIABLE = "AK_PAGE_NOT_CLASSIFIABLE"

env_settings = Settings()


def get_glossary(db: Session) -> list[schemas.AkGlossaryTermOut]:
    return [
        schemas.AkGlossaryTermOut(
            term=term.term, definition=term.definition, slug=glossary_anchor(term.term, term.id)
        )
        for term in AkPageRepository(db).get_glossary_terms()
    ]


def get_glossary_page(db: Session) -> schemas.AkGlossaryPageOut:
    """Where the woordenlijst is shown now: assistant citations link to the
    stable ``/woordenlijst`` address, which the site forwards to this page.
    """
    path = AkPageRepository(db).get_glossary_page_path()
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "AK_GLOSSARY_PAGE_NOT_FOUND")
    return schemas.AkGlossaryPageOut(path=path)


def _after_glossary_change(
    background_tasks: BackgroundTasks, term_id: int, terms: Sequence[str]
) -> None:
    background_tasks.add_task(run_glossary_refresh, list(dict.fromkeys(terms)))
    schedule(background_tasks, index_glossary, term_id)


def list_glossary_terms(db: Session) -> list[schemas.AkGlossaryTermDB]:
    return AkPageRepository(db).get_glossary_terms()


def _reject_duplicate_term(repo: AkPageRepository, term: str, ignore_id: int | None = None) -> None:
    existing = repo.get_glossary_term_by_term(term)
    if existing is not None and existing.id != ignore_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"AK_GLOSSARY_TERM_EXISTS: '{term}' staat al in de woordenlijst",
        )


def create_glossary_term(
    db: Session, item: schemas.AkGlossaryTermSaveIn, background_tasks: BackgroundTasks
) -> schemas.AkGlossaryTermDB:
    repo = AkPageRepository(db)
    _reject_duplicate_term(repo, item.term)
    created = repo.add_glossary_term(item.term, item.definition)
    db.commit()
    _after_glossary_change(background_tasks, created.id, [created.term])
    return created


def update_glossary_term(
    db: Session,
    term_id: int,
    item: schemas.AkGlossaryTermSaveIn,
    background_tasks: BackgroundTasks,
) -> schemas.AkGlossaryTermDB:
    repo = AkPageRepository(db)
    _reject_duplicate_term(repo, item.term, ignore_id=term_id)
    previous = repo.get_glossary_term(term_id)
    updated = repo.update_glossary_term(term_id, item.term, item.definition)
    if previous is None or updated is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_GLOSSARY_NOT_FOUND)
    db.commit()
    _after_glossary_change(background_tasks, term_id, [previous.term, updated.term])
    return updated


def delete_glossary_term(db: Session, term_id: int, background_tasks: BackgroundTasks) -> None:
    repo = AkPageRepository(db)
    previous = repo.get_glossary_term(term_id)
    if previous is None or not repo.delete_glossary_term(term_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_GLOSSARY_NOT_FOUND)
    db.commit()
    _after_glossary_change(background_tasks, term_id, [previous.term])


def get_urn_codes(db: Session, page_type: AkPageType) -> list[schemas.AkUrnCodeOut]:
    """The prefixes an editor can choose from, each with the next free urn:
    one past the highest number in use, so a pick never collides with an
    existing page (``ak_page_urn_uq`` covers unpublished pages too).
    """
    urn_type, labels = URN_CODES[page_type]
    numbers: dict[str, list[int]] = {code: [] for code in labels}
    for urn in AkPageRepository(db).get_urns(urn_type):
        code, number = split_urn(urn)
        if code in numbers:
            numbers[code].append(int(number) if number.isdigit() else -1)
    return [
        schemas.AkUrnCodeOut(
            code=code,
            label=label,
            count=len(numbers[code]),
            next_urn=f"urn:nl:ak:{urn_type}:{code}-{max(numbers[code], default=0) + 1:02d}",
        )
        for code, label in labels.items()
    ]


def get_taxonomy(db: Session) -> list[schemas.AkTaxonomyTermDB]:
    return AkPageRepository(db).get_all_terms()


def get_table_rows(
    db: Session,
    page_type: AkPageType,
    taxonomy_type: AkTaxonomyType | None,
    taxonomy_value: str | None,
    relation_target_path: str | None,
) -> list[schemas.AkRelatedPageOut]:
    return AkPageRepository(db).get_related_pages(
        page_type,
        taxonomy_type=taxonomy_type,
        taxonomy_value=taxonomy_value,
        relation_target_path=relation_target_path,
    )


def get_related_rows(
    db: Session, page_id: int, relation_type: AkPageType
) -> list[schemas.AkRelatedPageOut]:
    return AkPageRepository(db).get_relations_from_resolved(page_id, relation_type)


def get_classification(db: Session, page_id: int) -> schemas.AkPageClassification:
    repo = AkPageRepository(db)
    page = _require_page(repo, page_id)
    page_type = AkPageType(page.page_type)
    relation_types = RELATION_TARGETS.get(page_type, ())

    return schemas.AkPageClassification(
        page_id=page.id,
        page_type=page_type,
        urn=page.urn,
        wetgeving=wetgeving_from_urn(page_type, page.urn),
        axes=list(CLASSIFICATION_AXES.get(page_type, ())),
        relation_types=list(relation_types),
        term_ids=[term.id for term in repo.get_terms_for_page(page_id)],
        relations={
            relation_type: [r.to_page_id for r in repo.get_relations_from(page_id, relation_type)]
            for relation_type in relation_types
        },
    )


def update_terms(
    db: Session, page_id: int, item: schemas.AkPageTermsIn
) -> schemas.AkPageClassification:
    """Replace the page's whole term set. Every term must exist and belong to
    an axis this page type uses -- a vereiste-only AI-Act label on a
    maatregel would show up nowhere and only confuse the next editor.
    """
    repo = AkPageRepository(db)
    page = _require_page(repo, page_id)
    axes = CLASSIFICATION_AXES.get(AkPageType(page.page_type))
    if not axes:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, _ERR_NOT_CLASSIFIABLE)

    wanted = set(item.term_ids)
    terms = repo.get_terms_by_ids(list(wanted))
    if len(terms) != len(wanted):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "AK_TERM_NOT_FOUND")
    if any(term.taxonomy_type not in axes for term in terms):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "AK_TERM_AXIS_NOT_ALLOWED")

    repo.replace_terms(page_id, wanted)
    repo.mark_cms_owned(page_id)
    db.commit()
    return get_classification(db, page_id)


def update_relations(
    db: Session, page_id: int, item: schemas.AkPageRelationsIn
) -> schemas.AkPageClassification:
    repo = AkPageRepository(db)
    page = _require_page(repo, page_id)
    if item.relation_type not in RELATION_TARGETS.get(AkPageType(page.page_type), ()):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "AK_RELATION_TYPE_NOT_ALLOWED")

    wanted = set(item.to_page_ids)
    if page_id in wanted:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "AK_RELATION_SELF")
    types = repo.get_page_types(list(wanted))
    if len(types) != len(wanted) or any(t is not item.relation_type for t in types.values()):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "AK_RELATION_TARGET_INVALID")

    repo.replace_relations(page_id, item.relation_type, wanted)
    repo.mark_cms_owned(page_id)
    db.commit()
    return get_classification(db, page_id)


def get_tables(db: Session) -> list[schemas.AkTableLocation]:
    tables: list[schemas.AkTableLocation] = []
    for page_id, path, title, body in AkPageRepository(db).get_published_list_table_hosts():
        for config in parse_list_blocks(body):
            table = schemas.AkTableLocation(
                page_id=page_id, page_title=title, page_path=path, page_type=config["pageType"]
            )
            scope = config.get("scope")
            scope = scope if isinstance(scope, dict) else {}
            if scope.get("kind") == "taxonomy" and scope.get("taxonomyType") in AkTaxonomyType:
                table.scope_kind = "taxonomy"
                table.taxonomy_type = AkTaxonomyType(scope["taxonomyType"])
                table.taxonomy_value = scope.get("value")
            elif scope.get("kind") == "relation":
                table.scope_kind = "relation"
                table.relation_target_path = scope.get("targetPath")
            tables.append(table)
    return tables


def _urn_after_type_change(urn: str | None, to_type: AkPageType) -> str | None:
    if urn is None or to_type not in URN_CODES:
        return None
    return urn if urn.startswith(f"urn:nl:ak:{URN_CODES[to_type][0]}:") else None


def preview_type_change(
    db: Session, page_id: int, to_type: AkPageType, form_urn: str | None = None
) -> schemas.AkPageTypeChangePreview:
    """``form_urn`` is the code in the editor's form, which is what gets saved;
    None means the stored one.
    """
    repo = AkPageRepository(db)
    page = _require_page(repo, page_id)
    from_type = AkPageType(page.page_type)
    if from_type is AkPageType.SECTION:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "AK_TYPE_SECTION_FIXED")
    if to_type is from_type:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "AK_TYPE_UNCHANGED")

    axes = CLASSIFICATION_AXES.get(to_type, ())
    targets = RELATION_TARGETS.get(to_type, ())
    outgoing = [r for r in repo.get_relations_from(page_id) if r.relation_type not in targets]
    incoming = repo.get_relations_to(page_id, from_type)
    linked = repo.get_linked_pages(
        [r.to_page_id for r in outgoing] + [r.from_page_id for r in incoming]
    )
    kept, removed = [], []
    for relation in incoming:
        source = linked[relation.from_page_id]
        (kept if to_type in RELATION_TARGETS.get(source.page_type, ()) else removed).append(source)
    urn_before = page.urn if form_urn is None else (form_urn.strip() or None)
    urn_after = _urn_after_type_change(urn_before, to_type)
    overview = _overview_after_type_change(repo, page, to_type)

    return schemas.AkPageTypeChangePreview(
        page_id=page_id,
        from_type=from_type,
        to_type=to_type,
        is_published=page.published_revision_number is not None,
        removed_terms=[t for t in repo.get_terms_for_page(page_id) if t.taxonomy_type not in axes],
        removed_relations=[linked[r.to_page_id] for r in outgoing],
        removed_incoming=removed,
        kept_incoming=kept,
        urn_cleared=urn_before if urn_before and urn_after is None else None,
        in_navigation_before=page.in_navigation,
        in_navigation_after=to_type not in CLASSIFICATION_AXES,
        **overview,
    )


def _overview_after_type_change(
    repo: AkPageRepository, page: schemas.AkPageForEditing, to_type: AkPageType
) -> dict:
    """What a new page under this page's parent becomes, before and after the
    change: turning one maatregel into a plain page leaves "Maatregelen" mixed,
    and every later new page there silently becomes a plain page.
    """
    if page.parent_id is None:
        return {}
    parent = repo.get_page_for_editing(page.parent_id)
    if parent is None:
        return {}
    others = {
        AkPageType(child.page_type)
        for child in repo.get_children(page.parent_id)
        if child.id != page.id
    }
    parent_type = AkPageType(parent.page_type)
    before = derive_child_page_type(parent_type, others | {AkPageType(page.page_type)})
    after = derive_child_page_type(parent_type, others | {to_type})
    if before is after:
        return {}
    title = repo.get_linked_pages([parent.id])[parent.id].title
    return {
        "parent_title": title,
        "parent_child_type_before": before,
        "parent_child_type_after": after,
    }


def change_page_type(
    db: Session, page_id: int, item: schemas.AkPageTypeIn, background_tasks: BackgroundTasks
) -> schemas.AkPageTypeChangePreview:
    preview = _apply_type_change(db, page_id, item.page_type, form_urn=None)
    db.commit()
    if preview.is_published:
        schedule_rag_index(background_tasks, [page_id], published=True)
    return preview


def _apply_type_change(
    db: Session, page_id: int, to_type: AkPageType, form_urn: str | None
) -> schemas.AkPageTypeChangePreview:
    preview = preview_type_change(db, page_id, to_type, form_urn)
    repo = AkPageRepository(db)
    from_type = preview.from_type

    for term in preview.removed_terms:
        repo.unassign_term(page_id, term.id)
    for relation in repo.get_relations_from(page_id):
        if relation.relation_type not in RELATION_TARGETS.get(to_type, ()):
            repo.delete_relation(page_id, relation.to_page_id, relation.relation_type)
    for source in preview.removed_incoming:
        repo.delete_relation(source.page_id, page_id, from_type)
    for source in preview.kept_incoming:
        repo.delete_relation(source.page_id, page_id, from_type)
        repo.add_relation(source.page_id, page_id, to_type)

    stored_urn = _require_page(repo, page_id).urn if form_urn is None else form_urn
    repo.set_page_type(
        page_id,
        to_type,
        in_navigation=preview.in_navigation_after,
        urn=_urn_after_type_change((stored_urn or "").strip() or None, to_type),
    )
    repo.mark_cms_owned(page_id)
    return preview


def get_cms_tree(db: Session) -> list[schemas.AkPageCmsTreeNode]:
    return AkPageRepository(db).get_cms_tree()


def get_page_for_editing(db: Session, page_id: int) -> schemas.AkPageForEditing:
    page = AkPageRepository(db).get_page_for_editing(page_id)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_PAGE_NOT_FOUND)
    return page


def list_revisions(db: Session, page_id: int) -> list[schemas.AkPageRevisionSummary]:
    repo = AkPageRepository(db)
    if repo.get_page_for_editing(page_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_PAGE_NOT_FOUND)
    return repo.list_revisions(page_id)


def get_revision(db: Session, page_id: int, revision_id: int) -> schemas.AkPageRevisionDB:
    """A single past revision's full content.

    ``list_revisions`` deliberately leaves ``body`` out (see its docstring), so
    this is what the Revisies tab's "in concept ophalen" action calls once an
    editor wants to actually load one into the editor -- without publishing it,
    see ``AkPageEdit.vue``.
    """
    repo = AkPageRepository(db)
    if repo.get_page_for_editing(page_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_PAGE_NOT_FOUND)

    revision = repo.get_revision(revision_id)
    if revision is None or revision.page_id != page_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "AK_REVISION_NOT_FOUND")
    return revision


def save_revision(
    db: Session,
    page_id: int,
    item: schemas.AkRevisionSaveIn,
    edited_by: str | None = None,
) -> schemas.AkPageRevisionDB:
    """Append a draft revision.

    The optimistic-locking check is the point of ``base_revision_number``: two
    editors on the same page would otherwise both save happily, and the second
    save would bury the first without either of them noticing. Rejecting with
    409 lets the client keep the editor's text and show what happened.
    """
    repo = AkPageRepository(db)
    if repo.get_page_for_editing(page_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_PAGE_NOT_FOUND)

    current = repo.get_latest_revision_number(page_id)
    if current != item.base_revision_number:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"AK_REVISION_CONFLICT: page is at revision {current}, "
            f"you started from {item.base_revision_number}",
        )

    revision = repo.create_revision(page_id, item, edited_by=edited_by)
    repo.mark_cms_owned(page_id)
    db.commit()
    return revision


def update_page_metadata(
    db: Session,
    page_id: int,
    item: schemas.AkPageMetadataIn,
    background_tasks: BackgroundTasks | None = None,
) -> schemas.AkPageDB:
    """The Metadata tab's Opslaan. A soort change rides along in the same
    transaction, so a failing save leaves the page exactly as it was.
    """
    repo = AkPageRepository(db)
    form_urn = (item.urn or "").strip() or None
    to_type = item.page_type
    if to_type is AkPageType(_require_page(repo, page_id).page_type):
        to_type = None
    item.urn = _urn_after_type_change(form_urn, to_type) if to_type else form_urn
    if item.urn is not None:
        owner = repo.get_page_id_by_urn(item.urn)
        if owner is not None and owner != page_id:
            raise HTTPException(status.HTTP_409_CONFLICT, urn_in_use_message(item.urn))

    retyped = _apply_type_change(db, page_id, to_type, form_urn=form_urn or "") if to_type else None
    page = repo.update_page_metadata(
        page_id, schemas.AkPageUpdatable.model_validate(item.model_dump(exclude={"page_type"}))
    )
    if page is None:
        db.rollback()
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_PAGE_NOT_FOUND)
    repo.mark_cms_owned(page_id)
    db.commit()
    if retyped and retyped.is_published and background_tasks is not None:
        schedule_rag_index(background_tasks, [page_id], published=True)
    return page


def create_preview_link(
    db: Session,
    page_id: int,
    item: schemas.AkPreviewLinkIn,
    created_by: str | None = None,
) -> schemas.PreviewUrl:
    """Store the editor's current text under a random token and return the
    public URL that shows it in the real site layout ("Voorbeeld op website").

    Same idea as beheer's ``get_preview_link`` (a link into the public site),
    but with a snapshot instead of a flag: the text may not be saved yet, and
    the page may never have been published. The link stays valid for
    ``retract_preview_time`` seconds, so a refresh keeps working.
    """
    repo = AkPageRepository(db)
    page = _require_page(repo, page_id)

    now = datetime.datetime.now(datetime.UTC)
    token = secrets.token_urlsafe(32)
    repo.delete_expired_previews(now)
    repo.create_preview(
        token=token,
        page_id=page_id,
        title=item.title,
        body_html=render_ak_markdown(item.body, glossary_snippet=glossary_snippet(repo)),
        created_by=created_by,
        expires_dt=now + datetime.timedelta(seconds=env_settings.retract_preview_time),
    )
    db.commit()

    # The Home page is stored as "/index" but lives at the section root.
    public_path = "" if page.path == "/index" else page.path
    return schemas.PreviewUrl(
        url=f"{env_settings.preview_url}/nl/algoritmekader{public_path}?voorbeeld={token}"
    )


def schedule_rag_index(background_tasks, page_ids: list[int], published: bool) -> None:
    """Keep ``rag_chunk`` in step with what publish/unpublish just did."""
    if not page_ids:
        return
    if published:
        for page_id in page_ids:
            schedule(background_tasks, index_page, page_id)
    else:
        schedule(background_tasks, deindex_pages, list(page_ids))


def publish_revision(
    db: Session,
    page_id: int,
    item: schemas.AkPublishIn,
    background_tasks: BackgroundTasks,
    edited_by: str | None = None,
) -> schemas.AkPageForEditing:
    """Render the chosen revision and point the page at it.

    Rendering happens here rather than on save because that is what the model
    documents (``AkPageRevision.body``/``body_html``) and because a draft that is
    never published should never cost a render.

    Publishing anything other than the current latest revision is a rollback
    (the Revisies tab lets an editor pick any past version). Rather than just
    moving the ``published_revision_id`` pointer backwards, its content is
    first copied into a *new* revision, which becomes both the latest draft
    and the published one. Without this, the editor (which always loads the
    latest revision, see ``get_page_for_editing``) would keep showing the
    newer text the rollback was meant to undo, and the next "Concept
    opslaan"/"Publiceren" would silently resurrect it.
    """
    repo = AkPageRepository(db)
    page = repo.get_page_for_editing(page_id)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_PAGE_NOT_FOUND)

    revision = repo.get_revision(item.revision_id)
    if revision is None or revision.page_id != page_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "AK_REVISION_NOT_FOUND")

    target = revision
    if page.latest_revision is not None and revision.id != page.latest_revision.id:
        target = repo.create_revision(
            page_id,
            schemas.AkRevisionSaveIn(
                title=revision.title,
                summary=revision.summary,
                toelichting=revision.toelichting,
                body=revision.body,
                edit_comment=f"Hersteld vanuit versie {revision.revision_number}",
                base_revision_number=page.latest_revision.revision_number,
            ),
            edited_by=edited_by,
        )

    repo.sync_derived_fields(
        target.id,
        body_html=render_ak_markdown(target.body or "", glossary_snippet=glossary_snippet(repo)),
        rendered_dt=datetime.datetime.now(datetime.UTC),
        summary=target.summary,
    )
    repo.publish_page(page_id, target.id)
    repo.mark_cms_owned(page_id)
    schedule_rag_index(background_tasks, [page_id], published=True)
    db.commit()

    page = repo.get_page_for_editing(page_id)
    if page is None:  # pragma: no cover - the page was just verified to exist
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_PAGE_NOT_FOUND)
    return page


# -- Tree management (brok 4.5) ----------------------------------------------


def _require_page(repo: AkPageRepository, page_id: int) -> schemas.AkPageForEditing:
    page = repo.get_page_for_editing(page_id)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _ERR_PAGE_NOT_FOUND)
    return page


def _reject_slug_collision(
    repo: AkPageRepository, parent_id: int | None, slug: str, *, ignore_page_id: int | None = None
) -> None:
    """Check before writing, so the editor gets a sentence instead of a
    ``UNIQUE(parent_id, slug)`` integrity error from the driver.
    """
    existing = repo.get_by_parent_and_slug(parent_id, slug)
    if existing is not None and existing.id != ignore_page_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"AK_SLUG_TAKEN: '{slug}' already exists under this parent",
        )


def _reject_cycle(repo: AkPageRepository, page_id: int, new_parent_id: int | None) -> None:
    """Refuse to move a page underneath itself or one of its own descendants.

    Without this the branch becomes unreachable from the root and the recursive
    tree query spins until Postgres stops it. The database cannot catch this:
    it is a property of a path through the table, not of a single row.
    """
    if new_parent_id is None:
        return
    if new_parent_id == page_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "AK_MOVE_CYCLE: a page cannot be its own parent"
        )
    if page_id in repo.get_ancestor_ids(new_parent_id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "AK_MOVE_CYCLE: cannot move a page underneath one of its own descendants",
        )


def create_page(
    db: Session, item: schemas.AkPageCreateIn, edited_by: str | None = None
) -> schemas.AkPageForEditing:
    """Create a page and its first (unpublished) revision.

    Never published straight away: an empty page appearing in the navigation is
    worse than a page that does not exist yet. It shows up in the CMS tree
    immediately and on the public site only after someone publishes it.
    """
    repo = AkPageRepository(db)

    parent_type: AkPageType | None = None
    if item.parent_id is not None:
        parent = repo.get_page_for_editing(item.parent_id)
        if parent is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "AK_PARENT_NOT_FOUND")
        parent_type = AkPageType(parent.page_type)

    sibling_types = {AkPageType(child.page_type) for child in repo.get_children(item.parent_id)}
    page_type = derive_child_page_type(parent_type, sibling_types)
    slug = item.slug or slugify(item.title)
    _reject_slug_collision(repo, item.parent_id, slug)

    page = repo.add(
        schemas.AkPageIn(
            parent_id=item.parent_id,
            page_type=page_type,
            slug=slug,
            position=repo.next_position(item.parent_id),
            in_navigation=page_type not in CLASSIFICATION_AXES,
        )
    )
    repo.create_revision(
        page.id,
        schemas.AkRevisionSaveIn(title=item.title, base_revision_number=0),
        edited_by=edited_by,
    )
    repo.mark_cms_owned(page.id)
    db.commit()

    return _require_page(repo, page.id)


def move_page(db: Session, page_id: int, item: schemas.AkPageMoveIn) -> schemas.AkPageMoveResult:
    repo = AkPageRepository(db)
    page = _require_page(repo, page_id)

    _reject_cycle(repo, page_id, item.parent_id)
    _reject_slug_collision(repo, item.parent_id, page.slug, ignore_page_id=page_id)

    changed = repo.move_page(page_id, item.parent_id, item.position)
    repo.mark_cms_owned(page_id)
    db.commit()

    moved = repo.get_by_path(_require_page(repo, page_id).path)
    return schemas.AkPageMoveResult(page=moved, redirects_written=len(changed))


def rename_page(
    db: Session, page_id: int, item: schemas.AkPageRenameIn
) -> schemas.AkPageMoveResult:
    """Change the slug. Technically the same operation as a move -- the path of
    this page and of every descendant changes, and every old URL needs a
    redirect -- so it runs through the same code path.
    """
    repo = AkPageRepository(db)
    page = _require_page(repo, page_id)

    slug = slugify(item.slug)
    _reject_slug_collision(repo, page.parent_id, slug, ignore_page_id=page_id)

    changed = repo.move_page(
        page_id,
        page.parent_id,
        None,
        new_slug=slug,
        reason=AkPageRedirectReason.RENAME,
    )
    repo.mark_cms_owned(page_id)
    db.commit()

    renamed = repo.get_by_path(_require_page(repo, page_id).path)
    return schemas.AkPageMoveResult(page=renamed, redirects_written=len(changed))


def reorder_pages(db: Session, item: schemas.AkPageReorderIn) -> list[schemas.AkPageCmsTreeNode]:
    repo = AkPageRepository(db)
    repo.reorder_siblings(item.parent_id, item.ordered_ids)
    for page_id in item.ordered_ids:
        repo.mark_cms_owned(page_id)
    db.commit()
    return repo.get_cms_tree()


def get_unpublish_preview(db: Session, page_id: int) -> schemas.AkPageUnpublishPreview:
    """What an unpublish would take offline, so the confirmation can say so."""
    repo = AkPageRepository(db)
    page = _require_page(repo, page_id)

    return schemas.AkPageUnpublishPreview(
        page_id=page.id,
        title=page.latest_revision.title if page.latest_revision else None,
        path=page.path,
        published_descendant_count=repo.count_published_descendants(page_id),
    )


def unpublish_page(
    db: Session, page_id: int, background_tasks: BackgroundTasks
) -> schemas.AkPageUnpublishPreview:
    """Take a page and its whole subtree offline. Nothing is deleted -- every
    revision stays in place, only ``published_revision_id`` is cleared, so a
    later publish (of any revision, brok 4.2's rollback) brings it straight
    back.
    """
    repo = AkPageRepository(db)
    preview = get_unpublish_preview(db, page_id)

    affected = repo.unpublish_subtree(page_id)
    schedule_rag_index(background_tasks, affected, published=False)
    db.commit()

    return preview


def get_delete_preview(db: Session, page_id: int) -> schemas.AkPageDeletePreview:
    """What a delete would take with it, so the confirmation can say so."""
    repo = AkPageRepository(db)
    page = _require_page(repo, page_id)

    return schemas.AkPageDeletePreview(
        page_id=page.id,
        title=page.latest_revision.title if page.latest_revision else None,
        path=page.path,
        descendant_count=repo.count_descendants(page_id),
    )


def delete_page(db: Session, page_id: int) -> schemas.AkPageDeletePreview:
    """Delete a page and everything under it.

    Returns what was removed rather than an empty body, so the client can report
    it accurately instead of assuming only one page went.
    """
    repo = AkPageRepository(db)
    preview = get_delete_preview(db, page_id)
    parent_id = _require_page(repo, page_id).parent_id

    repo.delete_page(page_id)
    repo.renumber_siblings(parent_id)
    db.commit()

    return preview


def depth_warning(depth: int) -> str | None:
    """Non-blocking warning for a page deeper than the sidebar renders.

    The model allows any depth, the sidebar shows two levels. Without saying so
    the page exists but is unreachable through the navigation, which reads as a
    bug rather than as the editor's own choice.
    """
    if depth > _SIDEBAR_VISIBLE_DEPTH:
        return (
            f"Deze pagina staat op niveau {depth}. De zijbalk toont er twee, "
            "dus de pagina is wel bereikbaar via een link maar niet zichtbaar "
            "in de navigatie."
        )
    return None
