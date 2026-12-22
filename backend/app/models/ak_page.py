import datetime

from sqlalchemy import (
    CHAR,
    VARCHAR,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base
from app.domain.ak_content import AkPageRedirectReason, AkPageType, AkTaxonomyType

_AK_PAGE_ID_FK = "ak_page.id"
# Every relationship here is loaded explicitly by the repository layer via
# `selectinload`/`joinedload` -- `raise_on_sql` catches an accidental lazy
# load (an N+1 query) by raising instead of silently issuing it.
_LAZY_RAISE_ON_SQL = "raise_on_sql"


class AkPage(Base):
    """A content page of the Algoritmekader, positioned in a tree.

    The tree is an adjacency list on ``parent_id`` and supports **unlimited
    nesting depth** — nothing here caps it. ``depth`` is derived from the parent
    by the service layer as a convenience for queries; it describes where a page
    sits, it does not restrict where it may sit. How deep the navigation
    actually renders is a presentation choice made by its consumers.

    Title and body deliberately live on :class:`AkPageRevision` rather than
    here, so an editor can save a draft while the published version stays live.
    """

    __tablename__ = "ak_page"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    parent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey(_AK_PAGE_ID_FK, ondelete="cascade"), nullable=True, index=True
    )
    page_type: Mapped[AkPageType] = mapped_column(Enum(AkPageType), nullable=False, index=True)

    slug: Mapped[str] = mapped_column(VARCHAR(255), nullable=False)
    path: Mapped[str] = mapped_column(VARCHAR(1024), nullable=False)
    urn: Mapped[str | None] = mapped_column(VARCHAR(255), nullable=True, index=True)

    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    depth: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")

    # Whether this page appears in the sidebar. Derived from mkdocs.yml `nav:`
    # membership at import time, not from the `hide:` frontmatter — see below.
    in_navigation: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

    # The three hide_* flags mirror the source frontmatter, where `hide:` says
    # what to leave out *while rendering this page* — the navigation column, the
    # table of contents, the breadcrumb. `hide: navigation` is therefore not the
    # same statement as in_navigation: six section index pages carry it while
    # belonging in the sidebar. Filtering the tree on it would drop them.
    hide_navigation: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    hide_toc: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    hide_path: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    allow_excel_export: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )

    # Set on navigation entries that link out instead of rendering a page.
    external_url: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)

    # True once the CMS has written anything here (a revision or just metadata).
    # The markdown importer then leaves this page alone entirely -- including the
    # prune-pass, which would otherwise delete it when its source file goes away.
    # Source-driven and CMS-driven pages coexist this way; see brok 4.2/4.3 in
    # the internal design notes.
    cms_owned: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")

    # Which revision visitors see. NULL means never published (draft only).
    # use_alter defers this FK: ak_page and ak_page_revision reference each other.
    published_revision_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("ak_page_revision.id", ondelete="set null", use_alter=True),
        nullable=True,
    )

    # Populated by a DB trigger once search lands (brok 3.5 / E1).
    vector: Mapped[str | None] = mapped_column(TSVECTOR)

    create_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    update_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # No upper bound on depth: nesting is deliberately unrestricted. The lower
    # bound only asserts that a root page starts at 1.
    # urn uniqueness is a partial index: many pages have no urn, and multiple
    # NULLs must be allowed to coexist.
    #
    # UniqueConstraint("parent_id", "slug") does NOT protect root pages: in SQL,
    # NULL <> NULL, so every root row (parent_id IS NULL) is considered distinct
    # from every other, no matter its slug. The partial index below closes that
    # gap for the parent_id IS NULL case specifically — verified by testing two
    # root pages with the same slug against a live database, not assumed.
    __table_args__ = (
        UniqueConstraint("path", name="ak_page_path_uc"),
        UniqueConstraint("parent_id", "slug", name="ak_page_parent_slug_uc"),
        CheckConstraint("depth >= 1", name="ak_page_depth_ck"),
        Index(
            "ak_page_urn_uq",
            "urn",
            unique=True,
            postgresql_where=text("urn IS NOT NULL"),
        ),
        Index(
            "ak_page_root_slug_uq",
            "slug",
            unique=True,
            postgresql_where=text("parent_id IS NULL"),
        ),
    )

    parent = relationship(
        "AkPage",
        remote_side=[id],
        back_populates="children",
        lazy=_LAZY_RAISE_ON_SQL,
    )
    children = relationship(
        "AkPage",
        back_populates="parent",
        lazy=_LAZY_RAISE_ON_SQL,
        order_by="AkPage.position",
        cascade="all, delete-orphan",
    )
    # foreign_keys is required on both: two FK paths exist between these tables.
    revisions = relationship(
        "AkPageRevision",
        back_populates="page",
        lazy=_LAZY_RAISE_ON_SQL,
        foreign_keys="AkPageRevision.page_id",
        order_by="AkPageRevision.revision_number",
        cascade="all, delete-orphan",
    )
    published_revision = relationship(
        "AkPageRevision",
        lazy=_LAZY_RAISE_ON_SQL,
        foreign_keys=[published_revision_id],
        post_update=True,
    )


class AkPageRevision(Base):
    """One saved state of a page's content.

    Saving creates a new revision; publishing points
    ``AkPage.published_revision_id`` at it. Visitor queries always join on that
    pointer, so a draft can never leak to the public site.
    """

    __tablename__ = "ak_page_revision"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    page_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(_AK_PAGE_ID_FK, ondelete="cascade"), nullable=False, index=True
    )
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)

    title: Mapped[str] = mapped_column(VARCHAR(512), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    toelichting: Mapped[str | None] = mapped_column(Text, nullable=True)

    # body is markdown (what the editor edits); body_html is the rendered result
    # visitors get. Rendering happens server-side on publish — see the
    # "Renderpijplijn" section of the internal design notes.
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    rendered_dt: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    edited_by: Mapped[str | None] = mapped_column(VARCHAR(255), nullable=True)
    edit_comment: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)

    create_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("page_id", "revision_number", name="ak_page_revision_number_uc"),
    )

    page = relationship(
        "AkPage",
        back_populates="revisions",
        lazy=_LAZY_RAISE_ON_SQL,
        foreign_keys=[page_id],
    )


class AkTaxonomyTerm(Base):
    """One label in a closed vocabulary (onderwerp, rol, levenscyclus, ...).

    ``page_id`` is an optional link to the page that *describes* this term (so a
    tag badge can point somewhere) — it is not the assignment of the term to
    content. That assignment lives in :class:`AkPageTerm`. Deleting the
    describing page must not delete the term itself, only the link: hence
    ``ondelete="set null"``, not cascade.
    """

    __tablename__ = "ak_taxonomy_term"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    taxonomy_type: Mapped[AkTaxonomyType] = mapped_column(
        Enum(AkTaxonomyType), nullable=False, index=True
    )
    slug: Mapped[str] = mapped_column(VARCHAR(255), nullable=False)
    label: Mapped[str] = mapped_column(VARCHAR(512), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    page_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey(_AK_PAGE_ID_FK, ondelete="set null"), nullable=True, index=True
    )

    __table_args__ = (
        UniqueConstraint("taxonomy_type", "slug", name="ak_taxonomy_term_type_slug_uc"),
    )

    page = relationship("AkPage", lazy=_LAZY_RAISE_ON_SQL, foreign_keys=[page_id])


class AkPageTerm(Base):
    """Assignment of one taxonomy term to one page — the many-to-many join.

    ``term_id`` deliberately uses ``ondelete="restrict"``, the only RESTRICT
    relationship in this codebase so far: deleting a term that is still in use
    must fail loudly rather than silently strip the classification from every
    page that had it (see the internal design notes, "Gat 3"). Deleting
    the *page* is the opposite case — its assignments are meaningless without
    it, so ``page_id`` stays cascade.
    """

    __tablename__ = "ak_page_term"

    page_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(_AK_PAGE_ID_FK, ondelete="cascade"), primary_key=True
    )
    term_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ak_taxonomy_term.id", ondelete="restrict"), primary_key=True
    )

    # The composite PK above indexes (page_id, term_id), which does not serve a
    # term_id-only lookup efficiently. That reverse lookup — "how many pages use
    # this term?" — is exactly what the CMS needs to explain a RESTRICT failure,
    # so it gets its own index rather than relying on a sequential scan.
    __table_args__ = (Index("ix_ak_page_term_term_id", "term_id"),)


class AkPageRelation(Base):
    """A directed cross-reference between two pages — the level-3 graph.

    Covers measure -> requirement, tool -> requirement, tool -> measure. A
    requirement can be cited by many measures, which does not fit the tree
    (one parent per page), hence a separate many-to-many table alongside it.
    Storage stays one-directional, like the source content; the reverse list
    ("who cites this requirement") is a query on ``to_page_id``.

    ``relation_type`` reuses :class:`AkPageType` rather than a new enum with
    the same two values: it describes what kind of page is being pointed to,
    which is the same concept as a page's own type.

    Both sides cascade — unlike the RESTRICT on taxonomy terms, a reference to
    a page that no longer exists is meaningless, not something to preserve.
    """

    __tablename__ = "ak_page_relation"

    from_page_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(_AK_PAGE_ID_FK, ondelete="cascade"), primary_key=True
    )
    to_page_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(_AK_PAGE_ID_FK, ondelete="cascade"), primary_key=True
    )
    relation_type: Mapped[AkPageType] = mapped_column(Enum(AkPageType), primary_key=True)

    # The composite PK indexes (from_page_id, to_page_id, relation_type); the
    # reverse direction ("what points to this page?") needs its own index.
    __table_args__ = (
        CheckConstraint("from_page_id <> to_page_id", name="ak_page_relation_no_self_ck"),
        Index("ix_ak_page_relation_to_page_id", "to_page_id"),
    )


class AkPageSource(Base):
    """One source citation on a page (e.g. ``ADR: SV.13``).

    A page can have several, including repeated ``source_key`` values — this
    is free-form editorial content, not a closed vocabulary like taxonomy
    terms, so no uniqueness is enforced beyond the primary key.
    """

    __tablename__ = "ak_page_source"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    page_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(_AK_PAGE_ID_FK, ondelete="cascade"), nullable=False, index=True
    )
    source_key: Mapped[str] = mapped_column(VARCHAR(255), nullable=False)
    source_value: Mapped[str] = mapped_column(VARCHAR(512), nullable=False)

    page = relationship("AkPage", lazy=_LAZY_RAISE_ON_SQL)


class AkPageException(Base):
    """One boolean exception rule on a page, stored as raw text.

    The ``uitzondering:`` frontmatter field holds boolean expressions
    (``&&``, ``||``, parentheses), not labels — a join table cannot represent
    that, so the expression is kept as text and evaluated at filter time, the
    same way the current JavaScript filter logic does. This is decision logic
    that drives the beslishulp, not prose an editor writes; syntax validation
    belongs in the CMS form (D2/D3), not in storage.
    """

    __tablename__ = "ak_page_exception"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    page_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(_AK_PAGE_ID_FK, ondelete="cascade"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    expression: Mapped[str] = mapped_column(Text, nullable=False)

    page = relationship("AkPage", lazy=_LAZY_RAISE_ON_SQL)


class AkPageRedirect(Base):
    """An old URL that now redirects to a page.

    ``ondelete="cascade"`` on ``page_id``: if the page itself is gone for good,
    a redirect to it is as meaningless as a dangling cross-reference (same
    reasoning as :class:`AkPageRelation`). ``old_path`` is unique rather than
    merely indexed — the lookup this table exists for needs exactly that
    index, and uniqueness is also the correct constraint: one old URL cannot
    sensibly point at two different pages.
    """

    __tablename__ = "ak_page_redirect"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    old_path: Mapped[str] = mapped_column(VARCHAR(1024), nullable=False, unique=True)
    page_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(_AK_PAGE_ID_FK, ondelete="cascade"), nullable=False, index=True
    )
    reason: Mapped[AkPageRedirectReason] = mapped_column(Enum(AkPageRedirectReason), nullable=False)

    create_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    page = relationship("AkPage", lazy=_LAZY_RAISE_ON_SQL)


class AkPagePreview(Base):
    """A rendered snapshot of editor text, viewable on the public site by token.

    Lets the CMS open a page in its real layout before anything is saved or
    published. A snapshot rather than a flag on the page (the beheer approach,
    ``AlgoritmeVersion.preview_active``): unsaved text has nowhere else to
    live, and a random token cannot be guessed the way ``C{lars}`` can.
    Rows are short-lived; expired ones are removed whenever a new one is made.
    """

    __tablename__ = "ak_page_preview"

    token: Mapped[str] = mapped_column(VARCHAR(64), primary_key=True)
    page_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(_AK_PAGE_ID_FK, ondelete="cascade"), nullable=False, index=True
    )
    title: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)
    body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(VARCHAR(255), nullable=True)
    expires_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


class AkAsset(Base):
    """A single uploaded file (almost always an image).

    Deliberately has no foreign key to ``ak_page``: assets are referenced from
    within a page's markdown body by ``storage_key``, not through a join
    table (see the internal design notes, "ak_asset en ak_glossary_term
    staan bewust los").

    ``alt_text`` is nullable but ``is_decorative`` is not: the combination is
    what lets a query find assets missing accessibility text while correctly
    excluding ones marked as intentionally decorative.

    ``alt_text_needs_review`` covers what neither can express: an alt text that
    exists but is useless (``![image]``, ``![Format]``). Nulling it would
    destroy the only record of what the source said, so it is flagged instead.
    """

    __tablename__ = "ak_asset"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    storage_key: Mapped[str] = mapped_column(VARCHAR(512), nullable=False, unique=True)
    original_path: Mapped[str] = mapped_column(VARCHAR(1024), nullable=False)
    filename: Mapped[str] = mapped_column(VARCHAR(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(VARCHAR(255), nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)

    alt_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_decorative: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    alt_text_needs_review: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )

    # The source URL for a migrated hotlink; NULL for a CMS upload.
    source_url: Mapped[str | None] = mapped_column(VARCHAR(2048), nullable=True)

    title: Mapped[str | None] = mapped_column(VARCHAR(512), nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    a11y_confirmed_by: Mapped[str | None] = mapped_column(VARCHAR(255), nullable=True)
    content_sha256: Mapped[str | None] = mapped_column(CHAR(64), nullable=True, index=True)
    replaced_dt: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    uploaded_by: Mapped[str | None] = mapped_column(VARCHAR(255), nullable=True)
    create_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AkGlossaryTerm(Base):
    """One entry of the AK begrippenlijst — a standalone word list.

    Not linked to any page: ``pymdownx.snippets`` appends the whole glossary
    to every rendered page (see the internal design notes, the
    "Glossary-bron staat buiten de contentmap" warning), so there is no
    per-page assignment to model.
    """

    __tablename__ = "ak_glossary_term"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    term: Mapped[str] = mapped_column(VARCHAR(512), nullable=False, unique=True)
    definition: Mapped[str] = mapped_column(Text, nullable=False)
