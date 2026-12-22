import datetime
import hashlib
import re

from sqlalchemy import delete, func, literal, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app import models, schemas
from app.domain.ak_content import (
    LIST_BLOCK_MARKER,
    AkPageRedirectReason,
    AkPageType,
    AkTaxonomyType,
    derive_child_page_type,
    urn_in_use_message,
    wetgeving_from_urn,
)
from app.domain.errors import EntityConflictError, EntityValidationError
from app.utils.logger import get_logger

from .ar_content import ArContentRepository
from .index import IRepository

logger = get_logger(__name__)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_SPACE_BEFORE_PUNCTUATION_RE = re.compile(r"\s+([.,;:!?])")
_META_DESCRIPTION_MAX_LENGTH = 155
_MEDIA_KEY_RE = re.compile(r"""/api/media/([^\s"'()<>?#]+)""")


def _with_ancestors(page_ids: set[int], by_id: dict[int, models.AkPage]) -> set[int]:
    result: set[int] = set()
    for page_id in page_ids:
        current = by_id.get(page_id)
        while current is not None and current.id not in result:
            result.add(current.id)
            current = by_id.get(current.parent_id) if current.parent_id else None
    return result


def _media_keys_in(revision: models.AkPageRevision) -> set[str]:
    keys: set[str] = set()
    for text in (revision.body, revision.body_html):
        keys.update(_MEDIA_KEY_RE.findall(text or ""))
    return keys


def _strip_html_to_text(body_html: str | None) -> str:
    """Tags stripped, whitespace collapsed, truncated to ~155 characters —
    shared by every caller that needs a short plain-text taste of a page's
    rendered body. Returns ``""`` when there is nothing usable, never ``None``,
    so callers can decide their own empty-case behaviour instead of each
    re-checking for ``None``.
    """
    text = _WHITESPACE_RE.sub(" ", _HTML_TAG_RE.sub(" ", body_html or "")).strip()
    text = _SPACE_BEFORE_PUNCTUATION_RE.sub(r"\1", text)
    if not text:
        return ""
    if len(text) <= _META_DESCRIPTION_MAX_LENGTH:
        return text
    return text[:_META_DESCRIPTION_MAX_LENGTH].rstrip() + "…"


def derive_meta_description(summary: str | None, body_html: str | None, title: str) -> str:
    """A page's meta description: editorial ``summary`` if there is one,
    otherwise the opening text of ``body_html`` truncated to ~155 characters
    (the "eerste alinea van body afkappen" fallback from brok 3.7 — only
    20 of 251 AK pages have a ``summary``). Falls back to the title itself
    when even ``body_html`` is empty, so this never returns an empty string —
    the 3.7 gate requires no page ends up with a blank meta description.
    """
    if summary:
        return summary
    return _strip_html_to_text(body_html) or f"{title} — Algoritmekader"


def _derive_tile_summary(body_html: str | None) -> str | None:
    """The same truncated plain text as ``derive_meta_description``, but for a
    tile blurb rather than a ``<meta>`` tag — so it returns ``None`` instead of
    a fabricated ``"{title} — Algoritmekader"`` when there is nothing to show.
    That fallback text is fine hidden in a meta tag; underneath a tile whose
    heading already says the title, it would just repeat itself.

    ``AkChildCards.vue`` already handles ``None`` correctly (title-only tile,
    ``v-if="child.summary"``), so returning ``None`` here is the correct
    "nothing to add" signal, not a bug to work around.
    """
    return _strip_html_to_text(body_html) or None


class AkPageRepository(IRepository[schemas.AkPageIn, schemas.AkPageDB]):
    """Data access for the Algoritmekader page tree and its taxonomy.

    The tree is an adjacency list on ``ak_page.parent_id`` with no depth limit,
    so every traversal uses a recursive CTE rather than a fixed number of joins.
    Modelled on ``OrganisationRepository.get_descendant_org_ids`` — but on a real
    foreign key instead of a business-key VARCHAR.

    Taxonomy terms and their page assignments live here rather than in a
    separate repository: a term is never useful without the page tree it tags,
    and splitting them would mean every taxonomy query needs both repositories
    anyway.
    """

    def __init__(self, session: Session):
        self.session = session

    def get_all(self) -> list[schemas.AkPageDB]:
        stmt = select(models.AkPage).order_by(models.AkPage.depth, models.AkPage.position)
        return [schemas.AkPageDB.model_validate(page) for page in self.session.scalars(stmt).all()]

    def add(self, item: schemas.AkPageIn) -> schemas.AkPageDB:
        """Create a page, deriving ``depth`` and ``path`` from the parent.

        Both are derived here rather than accepted from the caller: they must
        stay consistent with the tree, and a client has no way to guarantee that.
        """
        depth, parent_path = self._parent_context(item.parent_id)

        page = models.AkPage(
            **item.model_dump(),
            depth=depth,
            path=f"{parent_path}/{item.slug}" if parent_path else f"/{item.slug}",
        )
        self.session.add(page)
        self.session.flush()

        return schemas.AkPageDB.model_validate(page)

    def upsert_page(
        self,
        item: schemas.AkPageIn,
        *,
        create_dt: datetime.datetime | None = None,
        update_dt: datetime.datetime | None = None,
    ) -> tuple[schemas.AkPageDB, bool]:
        """Create or update the page at the path ``item`` resolves to.

        Matches on ``(parent_id, slug)`` — via the same path derivation as
        ``add()`` — rather than on an id the caller cannot know in advance.
        Used by the bulk importer (B1), which re-runs against a checkout that
        mostly hasn't changed since the last run. ``create_dt``/``update_dt``
        let the importer set them from git history instead of "now"; the
        normal CMS write path never passes them.

        Returns ``(page, created)``.
        """
        depth, parent_path = self._parent_context(item.parent_id)
        path = f"{parent_path}/{item.slug}" if parent_path else f"/{item.slug}"

        existing = self.session.scalars(
            select(models.AkPage).where(models.AkPage.path == path)
        ).one_or_none()

        if existing is None:
            page = models.AkPage(**item.model_dump(), depth=depth, path=path)
            if create_dt is not None:
                page.create_dt = create_dt
            if update_dt is not None:
                page.update_dt = update_dt
            self.session.add(page)
            self.session.flush()
            return schemas.AkPageDB.model_validate(page), True

        for field, value in item.model_dump().items():
            setattr(existing, field, value)
        if update_dt is not None:
            existing.update_dt = update_dt
        self.session.flush()
        return schemas.AkPageDB.model_validate(existing), False

    def upsert_revision_if_changed(
        self,
        page_id: int,
        item: schemas.AkPageRevisionUpdatable,
        *,
        edited_by: str | None = None,
        create_dt: datetime.datetime | None = None,
    ) -> tuple[schemas.AkPageRevisionDB, bool]:
        """Write a new revision only if ``body`` differs from the latest one.

        Comparison is on ``body`` alone, not the whole revision — a title-only
        source correction does not need a new revision, and this keeps the
        importer's idempotency check to a single, well-defined rule instead of
        an open-ended "did anything change".

        Returns ``(revision, written)``; ``revision`` is the latest one either
        way, so the caller doesn't need a second query when nothing changed.
        """
        stmt = (
            select(models.AkPageRevision)
            .where(models.AkPageRevision.page_id == page_id)
            .order_by(models.AkPageRevision.revision_number.desc())
            .limit(1)
        )
        latest = self.session.scalars(stmt).first()
        new_hash = hashlib.sha256((item.body or "").encode("utf-8")).hexdigest()

        if latest is not None:
            latest_hash = hashlib.sha256((latest.body or "").encode("utf-8")).hexdigest()
            if latest_hash == new_hash:
                return schemas.AkPageRevisionDB.model_validate(latest), False

        revision = models.AkPageRevision(
            page_id=page_id,
            revision_number=(latest.revision_number + 1) if latest else 1,
            **item.model_dump(),
            edited_by=edited_by,
        )
        if create_dt is not None:
            revision.create_dt = create_dt
        self.session.add(revision)
        self.session.flush()

        return schemas.AkPageRevisionDB.model_validate(revision), True

    def sync_derived_fields(
        self,
        revision_id: int,
        *,
        body_html: str,
        rendered_dt: datetime.datetime,
        summary: str | None,
    ) -> None:
        """Keep a revision's *derived* fields in sync even when
        ``upsert_revision_if_changed`` decided ``body`` itself is unchanged
        (so no new revision was written). The render pipeline and the
        grid-cards summary backfill both need to (re)apply to already-
        imported pages whose body text hasn't changed since the previous
        import run — without that being treated as a content change.

        ``summary`` is only applied when the stored value is currently
        empty — this must never silently overwrite an editorial summary,
        same rule as the grid-cards backfill itself (see
        ``strip_grid_cards``'s docstring in the importer).
        """
        revision = self.session.get(models.AkPageRevision, revision_id)
        if revision is None:
            return
        revision.body_html = body_html
        revision.rendered_dt = rendered_dt
        if not revision.summary and summary:
            revision.summary = summary
        self.session.flush()

    def publish_page(self, page_id: int, revision_id: int) -> None:
        page = self.session.get(models.AkPage, page_id)
        if page is not None:
            page.published_revision_id = revision_id
            self.session.flush()

    def get_published_revision_bodies(self) -> list[tuple[int, str | None, str | None]]:
        """``(revision_id, body, body_html)`` of every page's live revision."""
        stmt = select(
            models.AkPageRevision.id, models.AkPageRevision.body, models.AkPageRevision.body_html
        ).join(models.AkPage, models.AkPage.published_revision_id == models.AkPageRevision.id)
        return [(row.id, row.body, row.body_html) for row in self.session.execute(stmt)]

    def set_body_html(self, revision_id: int, body_html: str) -> None:
        """Replace the rendered HTML only. ``rendered_dt`` is left alone: the
        CMS tree shows it as the publish date, and nothing was published.
        """
        self.session.execute(
            update(models.AkPageRevision)
            .where(models.AkPageRevision.id == revision_id)
            .values(body_html=body_html)
        )

    def unpublish_subtree(self, page_id: int) -> list[int]:
        """Take a page and everything under it offline together.

        A rubriek's tiles are its children's own titles/summaries (see the
        Tegels tab) -- leaving them live while the parent goes dark would
        strand them as pages reachable only by a direct URL, no longer linked
        from anywhere. So this always acts on the whole subtree, the same
        cascade semantics as ``delete_page``'s ``ON DELETE CASCADE``, except
        nothing is deleted: it only clears ``published_revision_id``, the
        revisions themselves stay intact for a later re-publish.

        Returns the ids that were actually live before this ran, for the
        caller to report back accurately.
        """
        subtree_ids = self.get_subtree_ids(page_id)
        affected = list(
            self.session.scalars(
                select(models.AkPage.id).where(
                    models.AkPage.id.in_(subtree_ids),
                    models.AkPage.published_revision_id.isnot(None),
                )
            ).all()
        )
        if affected:
            self.session.execute(
                update(models.AkPage)
                .where(models.AkPage.id.in_(affected))
                .values(published_revision_id=None)
            )
            self.session.flush()
        return affected

    def _parent_context(self, parent_id: int | None) -> tuple[int, str]:
        """Return ``(depth, path)`` for a new child of ``parent_id``.

        A root page starts at depth 1 with an empty parent path.
        """
        if parent_id is None:
            return 1, ""

        stmt = select(models.AkPage.depth, models.AkPage.path).where(models.AkPage.id == parent_id)
        parent = self.session.execute(stmt).one_or_none()
        if parent is None:
            raise ValueError(f"Parent page {parent_id} does not exist")

        return parent.depth + 1, parent.path

    def get_by_path(self, path: str) -> schemas.AkPageDB | None:
        stmt = select(models.AkPage).where(models.AkPage.path == path)
        page = self.session.scalars(stmt).one_or_none()

        return schemas.AkPageDB.model_validate(page) if page else None

    def get_page_with_content(self, path: str) -> schemas.AkPageWithContent | None:
        """Page + its published revision's title/body, for public read access.

        INNER JOIN on ``published_revision_id`` excludes unpublished pages by
        construction — a concept must never leak to a public reader, same
        principle as everywhere else visitor queries touch this model.
        """
        stmt = (
            select(
                models.AkPage.id,
                models.AkPage.path,
                models.AkPage.page_type,
                models.AkPage.hide_toc,
                models.AkPage.allow_excel_export,
                models.AkPage.urn,
                models.AkPageRevision.title,
                models.AkPageRevision.summary,
                models.AkPageRevision.body,
                models.AkPageRevision.body_html,
            )
            .join(
                models.AkPageRevision,
                models.AkPage.published_revision_id == models.AkPageRevision.id,
            )
            .where(models.AkPage.path == path)
        )
        row = self.session.execute(stmt).one_or_none()
        if row is None:
            return None

        page = schemas.AkPageWithContent.model_validate(row)
        page.tags = self._tags_for_page(row.id, row.urn)
        page.meta_description = derive_meta_description(row.summary, row.body_html, row.title)
        return page

    # Values these two axes use to mean "not applicable" -- tags.py's own
    # `replace_ai_act` drops badges with these slugs rather than showing an
    # empty-but-technically-true badge; reproduced here so the frontend
    # never has to special-case them.
    _AI_ACT_EXCLUDED_SLUGS = frozenset({"niet-van-toepassing", "uitzondering-van-toepassing"})

    def _tags_for_page(self, page_id: int, urn: str | None) -> schemas.AkPageTagsOut:
        by_axis: dict[AkTaxonomyType, list[schemas.AkTaxonomyTermDB]] = {}
        for term in self.get_terms_for_page(page_id):
            if term.slug in self._AI_ACT_EXCLUDED_SLUGS:
                continue
            by_axis.setdefault(term.taxonomy_type, []).append(term)

        return schemas.AkPageTagsOut(
            urn=urn,
            levenscyclus=by_axis.get(AkTaxonomyType.LEVENSCYCLUS, []),
            rollen=by_axis.get(AkTaxonomyType.ROL, []),
            onderwerp=by_axis.get(AkTaxonomyType.ONDERWERP, []),
            soort_toepassing=by_axis.get(AkTaxonomyType.SOORT_TOEPASSING, []),
            risicogroep=by_axis.get(AkTaxonomyType.RISICOGROEP, []),
            rol_ai_act=by_axis.get(AkTaxonomyType.ROL_AI_ACT, []),
            transparantieverplichting=by_axis.get(AkTaxonomyType.TRANSPARANTIEVERPLICHTING, []),
            systeemrisico=by_axis.get(AkTaxonomyType.SYSTEEMRISICO, []),
        )

    def delete_page(self, page_id: int) -> None:
        """Delete a page. Cascades to every AK child table (revisions, term
        assignments, relations in both directions, sources, exceptions,
        redirects) *and* to child pages via the existing ``ON DELETE CASCADE``
        foreign keys — one statement is enough.

        A Core ``DELETE`` rather than ``session.delete(page)``: the ORM version
        insists on cascading in Python first, which means loading
        ``AkPage.children``, and that relationship is ``lazy="raise_on_sql"``.
        Deleting a page that had children therefore raised instead of deleting
        — surfaced by the first test to delete a page with a subtree (brok 4.5).
        Letting the database do the cascade is both what this docstring always
        claimed and the only version that works.
        """
        self.session.execute(delete(models.AkPage).where(models.AkPage.id == page_id))
        self.session.flush()
        # Rows deleted underneath the ORM leave stale objects in the identity
        # map; without this a later get() could hand back a deleted page.
        self.session.expire_all()

    def get_migrated_page_ids(self) -> set[int]:
        """Every page with at least one ``reason = MIGRATION`` redirect —
        i.e. every page this importer has ever created. Used by the
        prune-pass to find pages no longer produced by the current run.
        """
        stmt = (
            select(models.AkPageRedirect.page_id)
            .where(models.AkPageRedirect.reason == AkPageRedirectReason.MIGRATION)
            .distinct()
        )
        return set(self.session.scalars(stmt).all())

    def get_navigation_tree(self, include_hidden: bool = False) -> list[schemas.AkPageTreeNode]:
        """Return the whole tree flat, ordered by depth then position.

        Flat rather than nested so it stays one query at any depth; the caller
        rebuilds the hierarchy from ``parent_id``. The title comes from the
        published revision, so an unpublished page has no title and
        ``is_published`` is False.

        ``summary`` falls back to text derived from ``body_html`` when the
        revision has none (``_derive_tile_summary``) — this is what
        ``AkChildCards.vue`` renders as a tile's blurb, so a page with content
        but no manually-entered summary still gets one instead of a bare title.
        Only reachable for published pages (the join is on
        ``published_revision_id``), so ``body_html`` is always already
        rendered by the time this runs.
        """
        revision = models.AkPageRevision
        page = models.AkPage

        stmt = (
            select(
                page.id,
                page.parent_id,
                page.page_type,
                page.slug,
                page.path,
                page.position,
                page.depth,
                page.in_navigation,
                page.hide_path,
                revision.title,
                revision.summary,
                revision.body_html,
                (page.published_revision_id.is_not(None)).label("is_published"),
            )
            .outerjoin(revision, page.published_revision_id == revision.id)
            .order_by(page.depth, page.position, page.id)
        )

        if not include_hidden:
            stmt = stmt.where(page.in_navigation.is_(True))

        rows = self.session.execute(stmt).all()
        nodes = [schemas.AkPageTreeNode.model_validate(row) for row in rows]
        for node, row in zip(nodes, rows, strict=True):
            node.summary = node.summary or _derive_tile_summary(row.body_html)
        return nodes

    def _latest_revision_number_subquery(self):
        """Per page, the highest ``revision_number``. Correlated subquery rather
        than a window function so it composes into a plain join.
        """
        revision = models.AkPageRevision
        return (
            select(
                revision.page_id,
                func.max(revision.revision_number).label("latest_number"),
            )
            .group_by(revision.page_id)
            .subquery()
        )

    def get_cms_tree(self) -> list[schemas.AkPageCmsTreeNode]:
        """The whole tree as the CMS needs it — including unpublished pages.

        Differs from ``get_navigation_tree`` in the one way that matters to an
        editor: the title comes from the *latest* revision, not the published
        one, so a page that was never published is still findable by name.
        ``has_unpublished_changes`` is true when the latest revision is not the
        published one, which is exactly the "draft waiting to go live" state.

        ``last_edited_dt`` is when the latest revision was written (falling
        back to the page row for a page without one); ``published_dt`` is when
        the live revision was rendered, i.e. published.
        """
        page = models.AkPage
        latest = self._latest_revision_number_subquery()
        latest_rev = aliased(models.AkPageRevision)
        published_rev = aliased(models.AkPageRevision)

        stmt = (
            select(
                page.id,
                page.parent_id,
                page.page_type,
                page.slug,
                page.path,
                page.position,
                page.depth,
                page.in_navigation,
                page.hide_path,
                page.cms_owned,
                page.urn,
                latest_rev.title,
                latest_rev.summary,
                (page.published_revision_id.is_not(None)).label("is_published"),
                (
                    latest_rev.id.is_not(None)
                    & (page.published_revision_id.is_distinct_from(latest_rev.id))
                ).label("has_unpublished_changes"),
                func.coalesce(latest_rev.create_dt, page.update_dt).label("last_edited_dt"),
                func.coalesce(published_rev.rendered_dt, published_rev.create_dt).label(
                    "published_dt"
                ),
            )
            .outerjoin(latest, latest.c.page_id == page.id)
            .outerjoin(
                latest_rev,
                (latest_rev.page_id == page.id)
                & (latest_rev.revision_number == latest.c.latest_number),
            )
            .outerjoin(published_rev, published_rev.id == page.published_revision_id)
            .order_by(page.depth, page.position, page.id)
        )

        nodes = [
            schemas.AkPageCmsTreeNode.model_validate(row) for row in self.session.execute(stmt)
        ]
        child_types: dict[int, set[AkPageType]] = {}
        for node in nodes:
            if node.parent_id is not None:
                child_types.setdefault(node.parent_id, set()).add(node.page_type)
        for node in nodes:
            node.child_type = derive_child_page_type(
                node.page_type, child_types.get(node.id, set())
            )
        return nodes

    def get_page_for_editing(self, page_id: int) -> schemas.AkPageForEditing | None:
        """A page plus the revision an editor should load.

        Deliberately not ``get_page_with_content``: that one INNER JOINs on
        ``published_revision_id`` (so drafts are invisible by construction) and
        looks up by ``path``. Both are right for a visitor and wrong here.
        """
        page = self.session.get(models.AkPage, page_id)
        if page is None:
            return None

        latest = self.session.scalars(
            select(models.AkPageRevision)
            .where(models.AkPageRevision.page_id == page_id)
            .order_by(models.AkPageRevision.revision_number.desc())
            .limit(1)
        ).first()

        published_number: int | None = None
        if page.published_revision_id is not None:
            published_number = self.session.scalar(
                select(models.AkPageRevision.revision_number).where(
                    models.AkPageRevision.id == page.published_revision_id
                )
            )

        result = schemas.AkPageForEditing.model_validate(page)
        result.latest_revision = (
            schemas.AkPageRevisionDB.model_validate(latest) if latest is not None else None
        )
        result.published_revision_number = published_number
        return result

    def list_revisions(self, page_id: int) -> list[schemas.AkPageRevisionSummary]:
        """Revision history, newest first. Bodies are left out on purpose: the
        history list of a long page would otherwise carry every version of its
        full text.
        """
        page = self.session.get(models.AkPage, page_id)
        published_id = page.published_revision_id if page is not None else None

        revision = models.AkPageRevision
        stmt = (
            select(
                revision.id,
                revision.revision_number,
                revision.title,
                revision.edited_by,
                revision.edit_comment,
                revision.create_dt,
                (revision.id == published_id).label("is_published")
                if published_id is not None
                else literal(False).label("is_published"),
            )
            .where(revision.page_id == page_id)
            .order_by(revision.revision_number.desc())
        )

        return [
            schemas.AkPageRevisionSummary.model_validate(row) for row in self.session.execute(stmt)
        ]

    def create_revision(
        self,
        page_id: int,
        item: schemas.AkRevisionSaveIn,
        *,
        edited_by: str | None = None,
    ) -> schemas.AkPageRevisionDB:
        """Always write a new revision — no content comparison.

        ``upsert_revision_if_changed`` exists for the importer and skips writing
        when ``body`` is byte-identical. That is wrong for an editor: it compares
        ``body`` alone, so a title-only correction would be silently dropped
        (no new revision *and* no update to the existing one). Two callers, two
        rules; keeping them apart is cheaper than one method with a flag.

        Conflict detection lives in the controller, which holds the
        ``base_revision_number`` the client started from.
        """
        latest_number = (
            self.session.scalar(
                select(func.max(models.AkPageRevision.revision_number)).where(
                    models.AkPageRevision.page_id == page_id
                )
            )
            or 0
        )

        revision = models.AkPageRevision(
            page_id=page_id,
            revision_number=latest_number + 1,
            title=item.title,
            summary=item.summary,
            toelichting=item.toelichting,
            body=item.body,
            edit_comment=item.edit_comment,
            edited_by=edited_by,
        )
        self.session.add(revision)
        self.session.flush()

        return schemas.AkPageRevisionDB.model_validate(revision)

    def get_latest_revision_number(self, page_id: int) -> int:
        """0 when the page has no revisions yet, so a first save can pass 0 as
        its ``base_revision_number`` without a special case.
        """
        return (
            self.session.scalar(
                select(func.max(models.AkPageRevision.revision_number)).where(
                    models.AkPageRevision.page_id == page_id
                )
            )
            or 0
        )

    def get_revision(self, revision_id: int) -> schemas.AkPageRevisionDB | None:
        revision = self.session.get(models.AkPageRevision, revision_id)
        return schemas.AkPageRevisionDB.model_validate(revision) if revision else None

    def update_page_metadata(
        self, page_id: int, item: schemas.AkPageUpdatable
    ) -> schemas.AkPageDB | None:
        """Update the editable metadata of an existing page.

        ``path`` and ``depth`` are untouched here by design — they are derived
        from the parent, and changing ``slug`` therefore has to go through the
        move/rename operation (brok 4.5) which also writes the redirects. This
        method is for the flags only.
        """
        page = self.session.get(models.AkPage, page_id)
        if page is None:
            return None

        for field, value in item.model_dump(exclude={"slug"}).items():
            setattr(page, field, value)
        try:
            self.session.flush()
        except IntegrityError as e:
            self.session.rollback()
            if item.urn and "ak_page_urn_uq" in str(e.orig):
                raise EntityConflictError(urn_in_use_message(item.urn)) from e
            raise

        return schemas.AkPageDB.model_validate(page)

    def get_glossary_page_path(self) -> str | None:
        """The published page whose text holds the woordenlijst block; the
        highest one in the tree if an editor has placed it more than once.
        """
        stmt = (
            select(models.AkPage.path)
            .join(
                models.AkPageRevision,
                models.AkPageRevision.id == models.AkPage.published_revision_id,
            )
            .where(
                models.AkPageRevision.body.contains('class="ak-glossary-block"', autoescape=True)
            )
            .order_by(models.AkPage.depth, models.AkPage.id)
            .limit(1)
        )
        return self.session.scalar(stmt)

    def get_page_id_by_urn(self, urn: str) -> int | None:
        return self.session.scalar(select(models.AkPage.id).where(models.AkPage.urn == urn))

    def get_urns(self, urn_type: str) -> list[str]:
        stmt = select(models.AkPage.urn).where(
            models.AkPage.urn.startswith(f"urn:nl:ak:{urn_type}:", autoescape=True)
        )
        return [urn for urn in self.session.scalars(stmt) if urn]

    def mark_cms_owned(self, page_id: int) -> None:
        """Hand ownership of this page from the markdown source to the CMS.

        From here on the importer skips it entirely, including the prune-pass.
        Called on every CMS write — a revision, a metadata change, or a publish
        — because any of those is a change the importer would otherwise undo.
        """
        page = self.session.get(models.AkPage, page_id)
        if page is not None and not page.cms_owned:
            page.cms_owned = True
            self.session.flush()

    def get_cms_owned_page_ids(self) -> set[int]:
        """Pages the importer must leave alone. Read once per import run rather
        than queried per page.
        """
        stmt = select(models.AkPage.id).where(models.AkPage.cms_owned.is_(True))
        return set(self.session.scalars(stmt).all())

    def get_by_parent_and_slug(self, parent_id: int | None, slug: str) -> schemas.AkPageDB | None:
        """Resolve a page the way ``upsert_page`` does — by the path derived from
        parent plus slug — without writing anything.

        The importer needs this to decide whether a page is CMS-owned *before*
        it starts overwriting it.
        """
        _, parent_path = self._parent_context(parent_id)
        path = f"{parent_path}/{slug}" if parent_path else f"/{slug}"
        return self.get_by_path(path)

    def get_sitemap_entries(self) -> list[schemas.AkSitemapEntryOut]:
        """Published, in-tree pages for ``sitemap.xml`` (brok 3.7).

        Published-only (INNER JOIN on ``published_revision_id``), same
        principle as ``get_page_with_content``. ``external_url`` rows are
        link-out placeholders with no local page to canonicalise, so they're
        excluded. ``lastmod`` comes from the revision's own ``create_dt``
        rather than ``AkPage.update_dt`` — that column has no ``onupdate``,
        so it never actually changes after a row is first written.
        """
        page = models.AkPage
        revision = models.AkPageRevision

        stmt = (
            select(page.path, revision.create_dt.label("lastmod"))
            .join(revision, page.published_revision_id == revision.id)
            .where(page.external_url.is_(None))
        )

        return [schemas.AkSitemapEntryOut.model_validate(row) for row in self.session.execute(stmt)]

    def get_published_bodies(self) -> list[tuple[str, str, str]]:
        """``(path, title, body_html)`` of every published, in-tree page, for the
        broken link checker."""
        page = models.AkPage
        revision = models.AkPageRevision

        stmt = (
            select(page.path, revision.title, revision.body_html)
            .join(revision, page.published_revision_id == revision.id)
            .where(page.external_url.is_(None), revision.body_html.is_not(None))
            .order_by(page.path)
        )

        return [(row.path, row.title, row.body_html) for row in self.session.execute(stmt)]

    def search_titles(self, query: str, limit: int = 8) -> list[schemas.AkSearchSuggestion]:
        page = models.AkPage
        revision = models.AkPageRevision
        pattern = "%" + re.sub(r"([\\%_])", r"\\\1", query) + "%"
        closeness = func.word_similarity(query, revision.title)

        stmt = (
            select(page.path, revision.title)
            .join(revision, page.published_revision_id == revision.id)
            .where(
                page.external_url.is_(None),
                or_(revision.title.ilike(pattern), page.slug.ilike(pattern), closeness > 0.5),
            )
            .order_by(
                or_(revision.title.ilike(pattern), page.slug.ilike(pattern)).desc(),
                closeness.desc(),
                revision.title,
            )
            .limit(limit)
        )

        return [
            schemas.AkSearchSuggestion.model_validate(row) for row in self.session.execute(stmt)
        ]

    def get_subtree_ids(self, page_id: int) -> list[int]:
        """Return ``page_id`` plus the ids of all its descendants.

        Used when moving or deleting a page: both operations have to act on the
        whole subtree, not just the page itself.
        """
        page = models.AkPage

        base = (
            select(page.id, literal(0).label("relative_depth"))
            .where(page.id == page_id)
            .cte(name="subtree", recursive=True)
        )
        descendants = select(page.id, (base.c.relative_depth + 1)).join(
            base, page.parent_id == base.c.id
        )
        subtree = base.union_all(descendants)

        return list(self.session.scalars(select(subtree.c.id)).all())

    def next_position(self, parent_id: int | None) -> int:
        """Position for a new page: last among its siblings.

        Placing it elsewhere is a reorder, which is a separate operation.
        """
        stmt = select(func.coalesce(func.max(models.AkPage.position), -1) + 1)
        stmt = stmt.where(
            models.AkPage.parent_id.is_(None)
            if parent_id is None
            else models.AkPage.parent_id == parent_id
        )

        return self.session.scalar(stmt) or 0

    # -- Tree mutation (brok 4.5) --------------------------------------------

    def get_ancestor_ids(self, page_id: int) -> list[int]:
        """The page's parent, grandparent, ... up to the root.

        Feeds the cycle check when moving: no ``CheckConstraint`` can express
        "this page may not become its own descendant", because that is a
        statement about a *path* through the table rather than about one row.
        """
        page = models.AkPage

        base = (
            select(page.parent_id.label("id"))
            .where(page.id == page_id)
            .cte(name="ancestors", recursive=True)
        )
        parents = select(page.parent_id).join(base, page.id == base.c.id)
        ancestors = base.union_all(parents)

        return [row for row in self.session.scalars(select(ancestors.c.id)).all() if row]

    def count_descendants(self, page_id: int) -> int:
        """How many pages disappear along with this one. The CMS shows this
        before asking to confirm a delete -- ``ON DELETE CASCADE`` is silent.
        """
        return len(self.get_subtree_ids(page_id)) - 1

    def count_published_descendants(self, page_id: int) -> int:
        """How many descendants (not counting the page itself) are currently
        live and would go offline along with it. Shown before confirming an
        unpublish, same reasoning as ``count_descendants`` for delete.
        """
        subtree_ids = [pid for pid in self.get_subtree_ids(page_id) if pid != page_id]
        if not subtree_ids:
            return 0
        stmt = select(func.count()).where(
            models.AkPage.id.in_(subtree_ids),
            models.AkPage.published_revision_id.isnot(None),
        )
        return self.session.scalar(stmt) or 0

    def get_children(self, parent_id: int | None) -> list[schemas.AkPageDB]:
        stmt = (
            select(models.AkPage)
            .where(
                models.AkPage.parent_id.is_(None)
                if parent_id is None
                else models.AkPage.parent_id == parent_id
            )
            .order_by(models.AkPage.position, models.AkPage.id)
        )
        return [schemas.AkPageDB.model_validate(p) for p in self.session.scalars(stmt).all()]

    def renumber_siblings(self, parent_id: int | None) -> None:
        """Close gaps in ``position`` so siblings are numbered 0, 1, 2, ...

        Dense renumbering rather than leaving holes: sparse positions drift
        further apart with every move and eventually make "insert between these
        two" impossible without a rewrite anyway.
        """
        for index, child in enumerate(self.get_children(parent_id)):
            page = self.session.get(models.AkPage, child.id)
            if page is not None and page.position != index:
                page.position = index
        self.session.flush()

    def reorder_siblings(self, parent_id: int | None, ordered_ids: list[int]) -> None:
        """Apply an explicit sibling order, then renumber densely.

        Ids not in ``ordered_ids`` keep their relative order and follow after --
        a client that sends a stale list rearranges what it knew about instead
        of dropping the rest to position 0.
        """
        known = {child.id for child in self.get_children(parent_id)}
        sequence = [page_id for page_id in ordered_ids if page_id in known]
        sequence += [child.id for child in self.get_children(parent_id) if child.id not in sequence]

        for index, page_id in enumerate(sequence):
            page = self.session.get(models.AkPage, page_id)
            if page is not None:
                page.position = index
        self.session.flush()

    def _rewrite_subtree_paths(self, page_id: int) -> list[tuple[int, str]]:
        """Recompute ``path`` and ``depth`` for a page and every descendant.

        Returns ``[(page_id, old_path), ...]`` for the rows whose path actually
        changed, so the caller can write exactly one redirect per changed path
        -- moving a rubriek rewrites its ~108 children too, and every one of
        those old URLs has to keep working.

        Walks the subtree top-down so a parent's new path is already stored by
        the time its children are recomputed.
        """
        changed: list[tuple[int, str]] = []

        def walk(current_id: int) -> None:
            page = self.session.get(models.AkPage, current_id)
            if page is None:
                return

            depth, parent_path = self._parent_context(page.parent_id)
            new_path = f"{parent_path}/{page.slug}" if parent_path else f"/{page.slug}"

            if page.path != new_path:
                changed.append((page.id, page.path))
                page.path = new_path
            page.depth = depth
            self.session.flush()

            for child in self.get_children(page.id):
                walk(child.id)

        walk(page_id)
        return changed

    def move_page(
        self,
        page_id: int,
        new_parent_id: int | None,
        new_position: int | None = None,
        *,
        new_slug: str | None = None,
        reason: AkPageRedirectReason = AkPageRedirectReason.MOVE,
    ) -> list[tuple[int, str]]:
        """Reparent and/or rename a page, taking its whole subtree with it.

        Renaming is deliberately the same operation as moving: both change
        ``path``, and therefore the path of every descendant, and both owe the
        old URLs a redirect. One implementation, one set of edge cases.

        Writes one ``ak_page_redirect`` per changed path and renumbers both the
        old and the new parent. Callers must validate first (cycle, slug
        collision) -- this method assumes the move is legal.

        Returns the ``(page_id, old_path)`` pairs it redirected.
        """
        page = self.session.get(models.AkPage, page_id)
        if page is None:
            return []

        old_parent_id = page.parent_id

        if new_slug is not None:
            page.slug = new_slug
        page.parent_id = new_parent_id
        self.session.flush()

        changed = self._rewrite_subtree_paths(page_id)

        # page_id, not a target path: move a page twice and both old paths still
        # resolve to its current location, so redirect chains cannot form.
        for changed_id, old_path in changed:
            if self.get_redirect_by_old_path(old_path) is None:
                self.add_redirect(old_path, changed_id, reason)

        if new_position is not None:
            siblings = [c.id for c in self.get_children(new_parent_id) if c.id != page_id]
            siblings.insert(max(0, min(new_position, len(siblings))), page_id)
            self.reorder_siblings(new_parent_id, siblings)
        else:
            self.renumber_siblings(new_parent_id)

        if old_parent_id != new_parent_id:
            self.renumber_siblings(old_parent_id)

        return changed

    def get_page_by_redirect(self, old_path: str) -> schemas.AkPageWithContent | None:
        """Resolve an old URL to the page's *current* published content.

        Only ever called after a direct ``path`` lookup came up empty. That
        order matters: a path can be reused (page X moved away from ``/a/b``,
        page Y later takes it), and the live page must win over a stale
        redirect -- otherwise an existing page becomes unreachable with no
        error anywhere.
        """
        redirect = self.get_redirect_by_old_path(old_path)
        if redirect is None:
            return None

        page = self.session.get(models.AkPage, redirect.page_id)
        if page is None:
            return None

        return self.get_page_with_content(page.path)

    # -- Previews ("Voorbeeld op website") ------------------------------------

    def create_preview(
        self,
        *,
        token: str,
        page_id: int,
        title: str,
        body_html: str,
        created_by: str | None,
        expires_dt: datetime.datetime,
    ) -> None:
        self.session.add(
            models.AkPagePreview(
                token=token,
                page_id=page_id,
                title=title,
                body_html=body_html,
                created_by=created_by,
                expires_dt=expires_dt,
            )
        )
        self.session.flush()

    def delete_expired_previews(self, now: datetime.datetime) -> int:
        """Remove previews whose link no longer works. Runs on every new
        preview and nightly from ``etl/jobs/remove_expired_ak_previews.py``,
        so the table only ever holds the last few minutes' worth.
        """
        result = self.session.execute(
            delete(models.AkPagePreview).where(models.AkPagePreview.expires_dt <= now)
        )
        return result.rowcount or 0  # ty:ignore[unresolved-attribute]

    def get_page_with_preview(
        self, token: str, path: str, now: datetime.datetime
    ) -> schemas.AkPageWithContent | None:
        """A page with a preview snapshot in place of its published content.

        Unlike ``get_page_with_content`` this does *not* require a published
        revision: previewing a page that was never published is half the
        point. The token alone grants access, so it must still be valid and
        belong to the page at ``path`` -- a token for page X never shows up
        under page Y's URL.
        """
        preview = self.session.get(models.AkPagePreview, token)
        if preview is None or preview.expires_dt <= now:
            return None

        page = self.session.get(models.AkPage, preview.page_id)
        if page is None or page.path != path:
            return None

        result = schemas.AkPageWithContent(
            id=page.id,
            path=page.path,
            page_type=page.page_type,
            title=preview.title or "",
            body=None,
            body_html=preview.body_html,
            hide_toc=page.hide_toc,
            allow_excel_export=page.allow_excel_export,
            is_preview=True,
        )
        result.tags = self._tags_for_page(page.id, page.urn)
        result.meta_description = derive_meta_description(
            None, preview.body_html, preview.title or ""
        )
        return result

    # -- Taxonomy -----------------------------------------------------------

    def add_term(self, item: schemas.AkTaxonomyTermIn) -> schemas.AkTaxonomyTermDB:
        term = models.AkTaxonomyTerm(**item.model_dump())
        self.session.add(term)
        self.session.flush()

        return schemas.AkTaxonomyTermDB.model_validate(term)

    def set_term_page(self, term_id: int, page_id: int | None) -> None:
        """Set or clear the page that describes a term (tag-badge target).

        No dedicated ``update_term`` exists — this is the one field the
        importer needs to change on an already-created term.
        """
        term = self.session.get(models.AkTaxonomyTerm, term_id)
        if term is not None:
            term.page_id = page_id
            self.session.flush()

    def get_terms_by_type(self, taxonomy_type: AkTaxonomyType) -> list[schemas.AkTaxonomyTermDB]:
        stmt = (
            select(models.AkTaxonomyTerm)
            .where(models.AkTaxonomyTerm.taxonomy_type == taxonomy_type)
            .order_by(models.AkTaxonomyTerm.position, models.AkTaxonomyTerm.id)
        )
        return [
            schemas.AkTaxonomyTermDB.model_validate(term) for term in self.session.scalars(stmt)
        ]

    def delete_term(self, term_id: int) -> None:
        """Delete a term, or fail if it is still assigned to any page.

        The RESTRICT foreign key on ``ak_page_term.term_id`` is what actually
        enforces this; here we only turn the resulting ``IntegrityError`` into a
        domain error the caller can act on (e.g. show "in use on N pages").
        """
        term = self.session.get(models.AkTaxonomyTerm, term_id)
        if term is None:
            return

        self.session.delete(term)
        try:
            self.session.flush()
        except IntegrityError as e:
            self.session.rollback()
            count = self.count_pages_for_term(term_id)
            raise EntityConflictError(
                f"Term {term_id} is still assigned to {count} page(s); unassign it first"
            ) from e

    def assign_term(self, page_id: int, term_id: int) -> None:
        self.session.add(models.AkPageTerm(page_id=page_id, term_id=term_id))
        self.session.flush()

    def unassign_term(self, page_id: int, term_id: int) -> None:
        stmt = select(models.AkPageTerm).where(
            models.AkPageTerm.page_id == page_id, models.AkPageTerm.term_id == term_id
        )
        assignment = self.session.scalars(stmt).one_or_none()
        if assignment is not None:
            self.session.delete(assignment)
            self.session.flush()

    def get_all_terms(self) -> list[schemas.AkTaxonomyTermDB]:
        stmt = select(models.AkTaxonomyTerm).order_by(
            models.AkTaxonomyTerm.taxonomy_type,
            models.AkTaxonomyTerm.position,
            models.AkTaxonomyTerm.id,
        )
        return [
            schemas.AkTaxonomyTermDB.model_validate(term) for term in self.session.scalars(stmt)
        ]

    def get_terms_by_ids(self, term_ids: list[int]) -> list[schemas.AkTaxonomyTermDB]:
        if not term_ids:
            return []
        stmt = select(models.AkTaxonomyTerm).where(models.AkTaxonomyTerm.id.in_(term_ids))
        return [
            schemas.AkTaxonomyTermDB.model_validate(term) for term in self.session.scalars(stmt)
        ]

    def replace_terms(self, page_id: int, term_ids: set[int]) -> None:
        current = {term.id for term in self.get_terms_for_page(page_id)}
        for term_id in current - term_ids:
            self.unassign_term(page_id, term_id)
        for term_id in term_ids - current:
            self.assign_term(page_id, term_id)

    def get_terms_for_page(self, page_id: int) -> list[schemas.AkTaxonomyTermDB]:
        stmt = (
            select(models.AkTaxonomyTerm)
            .join(models.AkPageTerm, models.AkPageTerm.term_id == models.AkTaxonomyTerm.id)
            .where(models.AkPageTerm.page_id == page_id)
            .order_by(models.AkTaxonomyTerm.taxonomy_type, models.AkTaxonomyTerm.position)
        )
        return [
            schemas.AkTaxonomyTermDB.model_validate(term) for term in self.session.scalars(stmt)
        ]

    def count_pages_for_term(self, term_id: int) -> int:
        """How many pages use this term — what a RESTRICT failure needs to explain."""
        stmt = select(func.count()).where(models.AkPageTerm.term_id == term_id)
        return self.session.scalar(stmt) or 0

    # -- Relations (the level-3 graph) ---------------------------------------

    def add_relation(
        self, from_page_id: int, to_page_id: int, relation_type: AkPageType
    ) -> schemas.AkPageRelationDB:
        """Create a directed cross-reference, or fail if it points at itself.

        The database CHECK constraint (``ak_page_relation_no_self_ck``) is the
        actual guarantee; this pre-check exists only to turn that into a
        readable domain error instead of a raw ``IntegrityError``.
        """
        if from_page_id == to_page_id:
            raise EntityValidationError(f"Page {from_page_id} cannot relate to itself")

        relation = models.AkPageRelation(
            from_page_id=from_page_id, to_page_id=to_page_id, relation_type=relation_type
        )
        self.session.add(relation)
        self.session.flush()

        return schemas.AkPageRelationDB.model_validate(relation)

    def get_relations_from(
        self, page_id: int, relation_type: AkPageType | None = None
    ) -> list[schemas.AkPageRelationDB]:
        """Outgoing relations — what ``page_id`` points to."""
        stmt = select(models.AkPageRelation).where(models.AkPageRelation.from_page_id == page_id)
        if relation_type is not None:
            stmt = stmt.where(models.AkPageRelation.relation_type == relation_type)

        return [
            schemas.AkPageRelationDB.model_validate(relation)
            for relation in self.session.scalars(stmt)
        ]

    def get_relations_to(
        self, page_id: int, relation_type: AkPageType | None = None
    ) -> list[schemas.AkPageRelationDB]:
        """Incoming relations — what points to ``page_id``.

        Backed by ``ix_ak_page_relation_to_page_id``: the composite primary key
        indexes ``from_page_id`` first, which does not serve this direction.
        """
        stmt = select(models.AkPageRelation).where(models.AkPageRelation.to_page_id == page_id)
        if relation_type is not None:
            stmt = stmt.where(models.AkPageRelation.relation_type == relation_type)

        return [
            schemas.AkPageRelationDB.model_validate(relation)
            for relation in self.session.scalars(stmt)
        ]

    def delete_relation(
        self, from_page_id: int, to_page_id: int, relation_type: AkPageType
    ) -> None:
        relation = self.session.get(
            models.AkPageRelation, (from_page_id, to_page_id, relation_type)
        )
        if relation is not None:
            self.session.delete(relation)
            self.session.flush()

    def replace_relations(
        self, page_id: int, relation_type: AkPageType, to_page_ids: set[int]
    ) -> None:
        current = {r.to_page_id for r in self.get_relations_from(page_id, relation_type)}
        for to_page_id in current - to_page_ids:
            self.delete_relation(page_id, to_page_id, relation_type)
        for to_page_id in to_page_ids - current:
            self.add_relation(page_id, to_page_id, relation_type)

    def get_linked_pages(self, page_ids: list[int]) -> dict[int, schemas.AkLinkedPage]:
        if not page_ids:
            return {}
        page = models.AkPage
        revision = models.AkPageRevision
        latest = self._latest_revision_number_subquery()
        stmt = (
            select(page.id, page.page_type, page.slug, revision.title)
            .outerjoin(latest, latest.c.page_id == page.id)
            .outerjoin(
                revision,
                (revision.page_id == page.id)
                & (revision.revision_number == latest.c.latest_number),
            )
            .where(page.id.in_(page_ids))
        )
        return {
            row.id: schemas.AkLinkedPage(
                page_id=row.id, title=row.title or row.slug, page_type=row.page_type
            )
            for row in self.session.execute(stmt)
        }

    def set_page_type(
        self, page_id: int, page_type: AkPageType, *, in_navigation: bool, urn: str | None
    ) -> None:
        page = self.session.get(models.AkPage, page_id)
        if page is not None:
            page.page_type = page_type
            page.in_navigation = in_navigation
            page.urn = urn
            self.session.flush()

    def get_published_list_table_hosts(self) -> list[tuple[int, str, str, str]]:
        """``(id, path, title, body)`` of every published page whose live body
        holds at least one list table.
        """
        page = models.AkPage
        revision = models.AkPageRevision
        stmt = (
            select(page.id, page.path, revision.title, revision.body)
            .join(revision, page.published_revision_id == revision.id)
            .where(revision.body.contains(LIST_BLOCK_MARKER))
            .order_by(page.path)
        )
        return [(row.id, row.path, row.title, row.body) for row in self.session.execute(stmt)]

    def get_page_types(self, page_ids: list[int]) -> dict[int, AkPageType]:
        if not page_ids:
            return {}
        stmt = select(models.AkPage.id, models.AkPage.page_type).where(
            models.AkPage.id.in_(page_ids)
        )
        return {row.id: AkPageType(row.page_type) for row in self.session.execute(stmt)}

    # -- Related pages (brok 3.4) ----------------------------------------------
    #
    # The badge/filterable-table macros the ETL importer now resolves
    # (``replace_list_and_tag_macros()``) need these two read queries: one
    # for the three big tables (scoped by taxonomy tag OR by "points at this
    # specific page" relation, or unscoped), one for the two small reverse
    # tables (a page's own outgoing relations, resolved to display data).

    def _terms_for_pages(self, page_ids: list[int]) -> dict[int, dict[AkTaxonomyType, list[str]]]:
        """Bulk-fetch rol/levenscyclus/onderwerp labels for a set of pages in
        one query, grouped by page then axis — avoids an N+1 per row when
        building a related-pages table (these tables have at most ~90 rows,
        but still, one query beats N).
        """
        if not page_ids:
            return {}

        axes = (AkTaxonomyType.ROL, AkTaxonomyType.LEVENSCYCLUS, AkTaxonomyType.ONDERWERP)
        stmt = (
            select(
                models.AkPageTerm.page_id,
                models.AkTaxonomyTerm.taxonomy_type,
                models.AkTaxonomyTerm.label,
            )
            .join(models.AkPageTerm, models.AkPageTerm.term_id == models.AkTaxonomyTerm.id)
            .where(
                models.AkPageTerm.page_id.in_(page_ids),
                models.AkTaxonomyTerm.taxonomy_type.in_(axes),
            )
            .order_by(models.AkTaxonomyTerm.position)
        )

        grouped: dict[int, dict[AkTaxonomyType, list[str]]] = {}
        for page_id, taxonomy_type, label in self.session.execute(stmt):
            grouped.setdefault(page_id, {}).setdefault(taxonomy_type, []).append(label)
        return grouped

    def get_related_pages(
        self,
        page_type: AkPageType,
        *,
        taxonomy_type: AkTaxonomyType | None = None,
        taxonomy_value: str | None = None,
        relation_target_path: str | None = None,
    ) -> list[schemas.AkRelatedPageOut]:
        """Pages of ``page_type``, for the three list_vereisten/maatregelen/
        hulpmiddelen macros — unscoped, or scoped by taxonomy tag
        (``levenscyclus``/``rollen``/``onderwerp``) or by an outgoing
        relation to one specific page (the ``vereiste/{slug}`` macro
        argument, already resolved to a path by the importer).

        Published-only (INNER JOIN on ``published_revision_id``), same
        principle as ``get_page_with_content``.
        """
        page = models.AkPage
        revision = models.AkPageRevision

        stmt = (
            select(page.id, page.path, page.urn, revision.title, revision.summary)
            .join(revision, page.published_revision_id == revision.id)
            .where(page.page_type == page_type)
        )

        if taxonomy_type is not None and taxonomy_value is not None:
            term = models.AkTaxonomyTerm
            page_term = models.AkPageTerm
            stmt = (
                stmt.join(page_term, page_term.page_id == page.id)
                .join(term, term.id == page_term.term_id)
                .where(term.taxonomy_type == taxonomy_type, term.slug == taxonomy_value)
            )
        elif relation_target_path is not None:
            target = aliased(page)
            relation = models.AkPageRelation
            stmt = (
                stmt.join(relation, relation.from_page_id == page.id)
                .join(target, target.id == relation.to_page_id)
                .where(target.path == relation_target_path)
            )

        stmt = stmt.order_by(revision.title)
        rows = self.session.execute(stmt).all()

        terms_by_page = self._terms_for_pages([row.id for row in rows])
        return [
            schemas.AkRelatedPageOut(
                id=row.id,
                path=row.path,
                urn=row.urn,
                title=row.title,
                summary=row.summary,
                page_type=page_type,
                wetgeving=wetgeving_from_urn(page_type, row.urn),
                rol=terms_by_page.get(row.id, {}).get(AkTaxonomyType.ROL, []),
                levenscyclus=terms_by_page.get(row.id, {}).get(AkTaxonomyType.LEVENSCYCLUS, []),
                onderwerp=terms_by_page.get(row.id, {}).get(AkTaxonomyType.ONDERWERP, []),
            )
            for row in rows
        ]

    def get_relations_from_resolved(
        self, page_id: int, relation_type: AkPageType
    ) -> list[schemas.AkRelatedPageOut]:
        """Outgoing relations from ``page_id``, resolved to display data —
        for the two reverse-listing macros
        (``list_vereisten_on_maatregelen_page``,
        ``list_maatregelen_on_hulpmiddelen_page``), which read the *current*
        page's own ``vereiste:``/``maatregel:`` frontmatter rather than a
        taxonomy or relation-target scope. No taxonomy chips on the original
        site's version of this table (just id + title), so ``rol``/
        ``levenscyclus``/``onderwerp`` are left empty here.
        """
        page = models.AkPage
        revision = models.AkPageRevision
        relation = models.AkPageRelation

        stmt = (
            select(page.id, page.path, page.urn, revision.title, revision.summary)
            .join(relation, relation.to_page_id == page.id)
            .join(revision, page.published_revision_id == revision.id)
            .where(relation.from_page_id == page_id, relation.relation_type == relation_type)
            .order_by(revision.title)
        )

        return [
            schemas.AkRelatedPageOut(
                id=row.id,
                path=row.path,
                urn=row.urn,
                title=row.title,
                summary=row.summary,
                page_type=relation_type,
                wetgeving=wetgeving_from_urn(relation_type, row.urn),
                rol=[],
                levenscyclus=[],
                onderwerp=[],
            )
            for row in self.session.execute(stmt)
        ]

    # -- Sources --------------------------------------------------------------

    def add_source(
        self, page_id: int, source_key: str, source_value: str
    ) -> schemas.AkPageSourceDB:
        source = models.AkPageSource(
            page_id=page_id, source_key=source_key, source_value=source_value
        )
        self.session.add(source)
        self.session.flush()

        return schemas.AkPageSourceDB.model_validate(source)

    def get_sources_for_page(self, page_id: int) -> list[schemas.AkPageSourceDB]:
        stmt = select(models.AkPageSource).where(models.AkPageSource.page_id == page_id)
        return [
            schemas.AkPageSourceDB.model_validate(source) for source in self.session.scalars(stmt)
        ]

    def delete_source(self, source_id: int) -> None:
        source = self.session.get(models.AkPageSource, source_id)
        if source is not None:
            self.session.delete(source)
            self.session.flush()

    # -- Exceptions -------------------------------------------------------------

    def add_exception(
        self, page_id: int, position: int, expression: str
    ) -> schemas.AkPageExceptionDB:
        exception = models.AkPageException(
            page_id=page_id, position=position, expression=expression
        )
        self.session.add(exception)
        self.session.flush()

        return schemas.AkPageExceptionDB.model_validate(exception)

    def get_exceptions_for_page(self, page_id: int) -> list[schemas.AkPageExceptionDB]:
        stmt = (
            select(models.AkPageException)
            .where(models.AkPageException.page_id == page_id)
            .order_by(models.AkPageException.position, models.AkPageException.id)
        )
        return [
            schemas.AkPageExceptionDB.model_validate(exception)
            for exception in self.session.scalars(stmt)
        ]

    def delete_exception(self, exception_id: int) -> None:
        exception = self.session.get(models.AkPageException, exception_id)
        if exception is not None:
            self.session.delete(exception)
            self.session.flush()

    # -- Redirects --------------------------------------------------------------

    def add_redirect(
        self, old_path: str, page_id: int, reason: AkPageRedirectReason
    ) -> schemas.AkPageRedirectDB:
        redirect = models.AkPageRedirect(old_path=old_path, page_id=page_id, reason=reason)
        self.session.add(redirect)
        self.session.flush()

        return schemas.AkPageRedirectDB.model_validate(redirect)

    def get_redirect_by_old_path(self, old_path: str) -> schemas.AkPageRedirectDB | None:
        """Backed by the unique index on ``old_path`` — the lookup this table exists for."""
        stmt = select(models.AkPageRedirect).where(models.AkPageRedirect.old_path == old_path)
        redirect = self.session.scalars(stmt).one_or_none()

        return schemas.AkPageRedirectDB.model_validate(redirect) if redirect else None

    def delete_redirect(self, redirect_id: int) -> None:
        redirect = self.session.get(models.AkPageRedirect, redirect_id)
        if redirect is not None:
            self.session.delete(redirect)
            self.session.flush()

    # -- Assets -------------------------------------------------------------

    def add_asset(self, item: schemas.AkAssetIn) -> schemas.AkAssetDB:
        asset = models.AkAsset(**item.model_dump())
        self.session.add(asset)
        self.session.flush()

        return schemas.AkAssetDB.model_validate(asset)

    def get_asset_by_storage_key(self, storage_key: str) -> schemas.AkAssetDB | None:
        stmt = select(models.AkAsset).where(models.AkAsset.storage_key == storage_key)
        asset = self.session.scalars(stmt).one_or_none()

        return schemas.AkAssetDB.model_validate(asset) if asset else None

    def get_asset(self, asset_id: int) -> schemas.AkAssetDB | None:
        asset = self.session.get(models.AkAsset, asset_id)

        return schemas.AkAssetDB.model_validate(asset) if asset else None

    def get_asset_by_original_path(self, original_path: str) -> schemas.AkAssetDB | None:
        """The asset migrated from this origin, if any.

        Newest-first, so the result is deterministic if an older run left two
        rows sharing an origin.
        """
        stmt = (
            select(models.AkAsset)
            .where(models.AkAsset.original_path == original_path)
            .order_by(models.AkAsset.id.desc())
        )
        asset = self.session.scalars(stmt).first()

        return schemas.AkAssetDB.model_validate(asset) if asset else None

    def get_assets(self, *, needs_attention_only: bool = False) -> list[schemas.AkAssetDB]:
        """The media library listing, newest first.

        ``needs_attention_only`` covers both failure modes: no alt text, and an
        alt text the importer flagged as unusable.
        """
        stmt = select(models.AkAsset)
        if needs_attention_only:
            stmt = stmt.where(
                models.AkAsset.mime_type.startswith("image/"),
                models.AkAsset.is_decorative.is_(False),
                or_(
                    models.AkAsset.alt_text.is_(None),
                    models.AkAsset.alt_text_needs_review.is_(True),
                ),
            )
        stmt = stmt.order_by(models.AkAsset.create_dt.desc(), models.AkAsset.id.desc())

        return [schemas.AkAssetDB.model_validate(asset) for asset in self.session.scalars(stmt)]

    def upsert_asset(self, item: schemas.AkAssetIn) -> tuple[schemas.AkAssetDB, bool]:
        """Insert, or update the existing row. Returns ``(asset, created)``.

        Editorial fields (``alt_text``, ``is_decorative``,
        ``alt_text_needs_review``) are never overwritten -- an editor may have
        curated them since the first import.
        """
        existing = self.session.scalars(
            select(models.AkAsset).where(models.AkAsset.storage_key == item.storage_key)
        ).one_or_none()

        # Fall back to the origin: a file that changes format yields a
        # different key, and matching only on storage_key would insert a
        # second row for the same origin.
        if existing is None and item.original_path:
            existing = self.session.scalars(
                select(models.AkAsset)
                .where(models.AkAsset.original_path == item.original_path)
                .order_by(models.AkAsset.id.desc())
            ).first()
            if existing is not None and existing.storage_key != item.storage_key:
                # The old object is now unreferenced. Not deleted from here:
                # this layer has no storage client, and an orphan is harmless
                # where a row pointing at nothing is not.
                logger.warning(
                    "Asset %r moved to %r (origin %s changed format) — the old "
                    "object is now orphaned in storage",
                    existing.storage_key,
                    item.storage_key,
                    item.original_path,
                )
                existing.storage_key = item.storage_key

        if existing is None:
            asset = models.AkAsset(**item.model_dump())
            self.session.add(asset)
            self.session.flush()
            return schemas.AkAssetDB.model_validate(asset), True

        for field in (
            "original_path",
            "filename",
            "mime_type",
            "width",
            "height",
            "byte_size",
            "source_url",
        ):
            setattr(existing, field, getattr(item, field))
        self.session.flush()

        return schemas.AkAssetDB.model_validate(existing), False

    def update_asset(
        self, asset_id: int, item: schemas.AkAssetUpdatable
    ) -> schemas.AkAssetDB | None:
        """Apply an editor's change and clear the review flag -- submitting the
        form means the asset has been looked at.
        """
        asset = self.session.get(models.AkAsset, asset_id)
        if asset is None:
            return None

        asset.alt_text = item.alt_text
        asset.is_decorative = item.is_decorative
        asset.title = item.title
        asset.alt_text_needs_review = False
        self.session.flush()

        return schemas.AkAssetDB.model_validate(asset)

    def delete_asset(self, asset_id: int) -> None:
        asset = self.session.get(models.AkAsset, asset_id)
        if asset is not None:
            self.session.delete(asset)
            self.session.flush()

    def get_asset_by_sha256(self, content_sha256: str, mime_type: str) -> schemas.AkAssetDB | None:
        stmt = (
            select(models.AkAsset)
            .where(
                models.AkAsset.content_sha256 == content_sha256,
                models.AkAsset.mime_type == mime_type,
            )
            .order_by(models.AkAsset.id)
        )
        asset = self.session.scalars(stmt).first()

        return schemas.AkAssetDB.model_validate(asset) if asset else None

    def record_replaced_file(
        self,
        asset_id: int,
        *,
        byte_size: int,
        page_count: int | None,
        content_sha256: str,
        a11y_confirmed_by: str | None,
        title: str | None,
    ) -> schemas.AkAssetDB | None:
        """New file details after the object under the same key was overwritten.
        ``title`` is only changed when one is given.
        """
        asset = self.session.get(models.AkAsset, asset_id)
        if asset is None:
            return None

        asset.byte_size = byte_size
        asset.page_count = page_count
        asset.content_sha256 = content_sha256
        asset.a11y_confirmed_by = a11y_confirmed_by
        asset.replaced_dt = datetime.datetime.now(datetime.UTC)
        if title:
            asset.title = title
        self.session.flush()

        return schemas.AkAssetDB.model_validate(asset)

    def find_pages_linking_to(self, url: str) -> list[tuple[int, str, bool]]:
        """``(page_id, title, published)`` for every page whose live or newest
        revision contains ``url``.
        """
        page = models.AkPage
        revision = models.AkPageRevision
        newest = (
            select(func.max(revision.id))
            .where(revision.page_id == page.id)
            .correlate(page)
            .scalar_subquery()
        )
        stmt = (
            select(page.id, revision.title, revision.id == page.published_revision_id)
            .join(revision, revision.page_id == page.id)
            .where(
                revision.body.contains(url, autoescape=True),
                (revision.id == page.published_revision_id) | (revision.id == newest),
            )
            .order_by(revision.id.desc())
        )
        found: dict[int, tuple[int, str, bool]] = {}
        for page_id, title, is_published in self.session.execute(stmt):
            previous = found.get(page_id)
            found[page_id] = (
                page_id,
                previous[1] if previous else title,
                bool(is_published) or bool(previous and previous[2]),
            )
        return sorted(found.values(), key=lambda row: row[1].lower())

    # -- Glossary -------------------------------------------------------------

    def add_glossary_term(self, term: str, definition: str) -> schemas.AkGlossaryTermDB:
        glossary_term = models.AkGlossaryTerm(term=term, definition=definition)
        self.session.add(glossary_term)
        self.session.flush()

        return schemas.AkGlossaryTermDB.model_validate(glossary_term)

    def get_glossary_terms(self) -> list[schemas.AkGlossaryTermDB]:
        stmt = select(models.AkGlossaryTerm).order_by(models.AkGlossaryTerm.term)
        return [
            schemas.AkGlossaryTermDB.model_validate(term) for term in self.session.scalars(stmt)
        ]

    def update_glossary_term(
        self, term_id: int, term: str, definition: str
    ) -> schemas.AkGlossaryTermDB | None:
        glossary_term = self.session.get(models.AkGlossaryTerm, term_id)
        if glossary_term is None:
            return None
        glossary_term.term = term
        glossary_term.definition = definition
        self.session.flush()

        return schemas.AkGlossaryTermDB.model_validate(glossary_term)

    def delete_glossary_term(self, term_id: int) -> bool:
        glossary_term = self.session.get(models.AkGlossaryTerm, term_id)
        if glossary_term is None:
            return False
        self.session.delete(glossary_term)
        self.session.flush()
        return True

    def get_glossary_term(self, term_id: int) -> schemas.AkGlossaryTermDB | None:
        glossary_term = self.session.get(models.AkGlossaryTerm, term_id)
        return schemas.AkGlossaryTermDB.model_validate(glossary_term) if glossary_term else None

    def get_glossary_term_by_term(self, term: str) -> schemas.AkGlossaryTermDB | None:
        stmt = select(models.AkGlossaryTerm).where(models.AkGlossaryTerm.term == term)
        glossary_term = self.session.scalars(stmt).one_or_none()

        return schemas.AkGlossaryTermDB.model_validate(glossary_term) if glossary_term else None

    def upsert_glossary_term(
        self, term: str, definition: str
    ) -> tuple[schemas.AkGlossaryTermDB, bool]:
        """Create or update by ``term`` — the importer re-runs against a
        checkout that mostly hasn't changed, and ``term`` is unique.

        Returns ``(glossary_term, created)``.
        """
        existing = self.session.scalars(
            select(models.AkGlossaryTerm).where(models.AkGlossaryTerm.term == term)
        ).one_or_none()

        if existing is None:
            glossary_term = models.AkGlossaryTerm(term=term, definition=definition)
            self.session.add(glossary_term)
            self.session.flush()
            return schemas.AkGlossaryTermDB.model_validate(glossary_term), True

        existing.definition = definition
        self.session.flush()
        return schemas.AkGlossaryTermDB.model_validate(existing), False

    # -- Export ---------------------------------------------------------------

    def get_export(self) -> schemas.AkExport:
        """Every published page plus the ancestors that hold the tree together,
        keyed by path so the result loads into a database with other ids.
        """
        pages = list(self.session.scalars(select(models.AkPage)).all())
        by_id = {page.id: page for page in pages}

        published_ids = {page.id for page in pages if page.published_revision_id is not None}
        exported_ids = _with_ancestors(published_ids, by_id)

        revisions = {
            revision.id: revision
            for revision in self.session.scalars(
                select(models.AkPageRevision).where(
                    models.AkPageRevision.id.in_(
                        [by_id[page_id].published_revision_id for page_id in published_ids]
                    )
                )
            )
        }

        terms = list(self.session.scalars(select(models.AkTaxonomyTerm)).all())
        term_by_id = {term.id: term for term in terms}
        terms_by_page: dict[int, list[schemas.AkExportTermRef]] = {}
        for assignment in self.session.scalars(
            select(models.AkPageTerm).where(models.AkPageTerm.page_id.in_(published_ids))
        ):
            term = term_by_id[assignment.term_id]
            terms_by_page.setdefault(assignment.page_id, []).append(
                schemas.AkExportTermRef(taxonomy_type=term.taxonomy_type, slug=term.slug)
            )

        sources_by_page: dict[int, list[schemas.AkPageSourceUpdatable]] = {}
        for source in self.session.scalars(
            select(models.AkPageSource)
            .where(models.AkPageSource.page_id.in_(published_ids))
            .order_by(models.AkPageSource.id)
        ):
            sources_by_page.setdefault(source.page_id, []).append(
                schemas.AkPageSourceUpdatable.model_validate(source)
            )

        exceptions_by_page: dict[int, list[schemas.AkPageExceptionUpdatable]] = {}
        for exception in self.session.scalars(
            select(models.AkPageException)
            .where(models.AkPageException.page_id.in_(published_ids))
            .order_by(models.AkPageException.position, models.AkPageException.id)
        ):
            exceptions_by_page.setdefault(exception.page_id, []).append(
                schemas.AkPageExceptionUpdatable.model_validate(exception)
            )

        def path_of(page_id: int | None) -> str | None:
            return by_id[page_id].path if page_id in exported_ids else None

        export_pages = []
        media_keys: set[str] = set()
        for page in sorted((by_id[i] for i in exported_ids), key=lambda p: (p.depth, p.position)):
            revision = revisions.get(page.published_revision_id)
            if revision is not None:
                media_keys.update(_media_keys_in(revision))
            export_pages.append(
                schemas.AkExportPage(
                    path=page.path,
                    parent_path=path_of(page.parent_id),
                    page_type=page.page_type,
                    slug=page.slug,
                    position=page.position,
                    urn=page.urn,
                    in_navigation=page.in_navigation,
                    hide_navigation=page.hide_navigation,
                    hide_toc=page.hide_toc,
                    hide_path=page.hide_path,
                    allow_excel_export=page.allow_excel_export,
                    external_url=page.external_url,
                    cms_owned=page.cms_owned,
                    revision=schemas.AkExportRevision.model_validate(revision)
                    if revision is not None
                    else None,
                    terms=terms_by_page.get(page.id, []),
                    sources=sources_by_page.get(page.id, []),
                    exceptions=exceptions_by_page.get(page.id, []),
                )
            )

        relations = [
            schemas.AkExportRelation(
                from_path=by_id[relation.from_page_id].path,
                to_path=by_id[relation.to_page_id].path,
                relation_type=relation.relation_type,
            )
            for relation in self.session.scalars(
                select(models.AkPageRelation).where(
                    models.AkPageRelation.from_page_id.in_(published_ids),
                    models.AkPageRelation.to_page_id.in_(published_ids),
                )
            )
        ]

        redirects = [
            schemas.AkExportRedirect(
                old_path=redirect.old_path,
                page_path=by_id[redirect.page_id].path,
                reason=redirect.reason,
            )
            for redirect in self.session.scalars(
                select(models.AkPageRedirect)
                .where(models.AkPageRedirect.page_id.in_(published_ids))
                .order_by(models.AkPageRedirect.old_path)
            )
        ]

        media_keys |= self._media_keys_in_published_ar_texts()

        assets = [
            schemas.AkExportAsset.model_validate(asset)
            for asset in self.session.scalars(
                select(models.AkAsset)
                .where(models.AkAsset.storage_key.in_(media_keys))
                .order_by(models.AkAsset.storage_key)
            )
        ]

        return schemas.AkExport(
            pages=export_pages,
            taxonomy_terms=[
                schemas.AkExportTerm(
                    taxonomy_type=term.taxonomy_type,
                    slug=term.slug,
                    label=term.label,
                    position=term.position,
                    page_path=path_of(term.page_id),
                )
                for term in sorted(terms, key=lambda t: (t.taxonomy_type.value, t.position, t.id))
            ],
            relations=relations,
            redirects=redirects,
            glossary=[
                schemas.AkGlossaryTermIn(term=term.term, definition=term.definition)
                for term in self.session.scalars(
                    select(models.AkGlossaryTerm).order_by(models.AkGlossaryTerm.id)
                )
            ],
            assets=assets,
        )

    def _media_keys_in_published_ar_texts(self) -> set[str]:
        tree = ArContentRepository(self.session).get_published_content_tree()
        return {
            key
            for groups in tree.values()
            for fields in groups.values()
            for body in fields.values()
            for key in _MEDIA_KEY_RE.findall(body)
        }
