import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from app.domain.ak_content import AkPageRedirectReason, AkPageType, AkTaxonomyType
from app.utils.html import strip_html

_SPACE_RUN_RE = re.compile(r"[ \t]{2,}")


def _plain_text(value: str) -> str:
    stripped = strip_html(value)
    return value if stripped == value else _SPACE_RUN_RE.sub(" ", stripped).strip()


PlainText = Annotated[str, AfterValidator(_plain_text)]


class AkPageUpdatable(BaseModel):
    """Fields an editor may change on an existing page.

    ``path`` and ``depth`` are absent on purpose: both are derived server-side
    from the parent, so accepting them from a client would allow an inconsistent
    tree.
    """

    slug: str
    position: int = 0
    urn: str | None = None
    in_navigation: bool = True
    hide_navigation: bool = False
    hide_toc: bool = False
    hide_path: bool = False
    allow_excel_export: bool = False
    external_url: str | None = None

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkPageIn(AkPageUpdatable):
    """A new page. ``parent_id`` is None for a root page."""

    parent_id: int | None = None
    page_type: AkPageType


class AkPageDB(AkPageIn):
    id: int
    path: str
    depth: int
    published_revision_id: int | None = None
    cms_owned: bool = False
    create_dt: datetime
    update_dt: datetime


class AkPageRevisionUpdatable(BaseModel):
    """The editable content of a page.

    ``body_html``/``rendered_dt`` are set by the render pipeline (brok 2.1),
    not by an editor — included here so the importer can pass them straight
    through to ``upsert_revision_if_changed`` alongside the source ``body``.
    """

    title: str
    summary: str | None = None
    toelichting: str | None = None
    body: str | None = None
    body_html: str | None = None
    rendered_dt: datetime | None = None
    edit_comment: str | None = None

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkPageRevisionIn(AkPageRevisionUpdatable):
    page_id: int
    edited_by: str | None = None


class AkPageRevisionDB(AkPageRevisionIn):
    id: int
    revision_number: int
    body_html: str | None = None
    rendered_dt: datetime | None = None
    create_dt: datetime


class AkTaxonomyTermUpdatable(BaseModel):
    """Fields an editor may change on an existing term.

    ``taxonomy_type`` is absent: it is not editable after creation — moving a
    term to a different axis is a different action (delete and recreate), not
    an update, because it would silently change the meaning of every existing
    assignment.
    """

    slug: str
    label: str
    position: int = 0
    page_id: int | None = None

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkTaxonomyTermIn(AkTaxonomyTermUpdatable):
    taxonomy_type: AkTaxonomyType


class AkTaxonomyTermDB(AkTaxonomyTermIn):
    id: int


class AkPageRelationIn(BaseModel):
    """A directed cross-reference between two pages.

    No ``Updatable``/``id`` chain here: the composite key (all three fields)
    *is* the identity of a relation — there is nothing to partially update,
    only create or delete.
    """

    from_page_id: int
    to_page_id: int
    relation_type: AkPageType

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkPageRelationDB(AkPageRelationIn):
    """Identical to ``AkPageRelationIn``: nothing is generated server-side."""


class AkPageSourceUpdatable(BaseModel):
    source_key: str
    source_value: str

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkPageSourceIn(AkPageSourceUpdatable):
    page_id: int


class AkPageSourceDB(AkPageSourceIn):
    id: int


class AkPageExceptionUpdatable(BaseModel):
    """A single boolean exception rule, stored as raw text.

    ``expression`` is not parsed or validated here — syntax checking is a CMS
    form concern (D2/D3), not something the storage schema enforces.
    """

    position: int = 0
    expression: str

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkPageExceptionIn(AkPageExceptionUpdatable):
    page_id: int


class AkPageExceptionDB(AkPageExceptionIn):
    id: int


class AkPageRedirectIn(BaseModel):
    """An old URL that now redirects to a page.

    No ``Updatable``/partial-update chain: a redirect is set once (on import
    or on move/rename) and only ever deleted, never edited in place.
    """

    old_path: str
    page_id: int
    reason: AkPageRedirectReason

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkPageRedirectDB(AkPageRedirectIn):
    id: int
    create_dt: datetime


class AkAssetUpdatable(BaseModel):
    """Fields an editor may change after upload. Saving always clears
    ``alt_text_needs_review``.
    """

    alt_text: PlainText | None = None
    is_decorative: bool = False
    title: PlainText | None = None

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkAssetIn(AkAssetUpdatable):
    storage_key: str
    original_path: str
    filename: str
    mime_type: str
    width: int | None = None
    height: int | None = None
    byte_size: int
    uploaded_by: str | None = None
    alt_text_needs_review: bool = False
    source_url: str | None = None
    page_count: int | None = None
    a11y_confirmed_by: str | None = None
    content_sha256: str | None = None


class AkAssetDB(AkAssetIn):
    id: int
    create_dt: datetime
    replaced_dt: datetime | None = None


class AkAssetConstraints(BaseModel):
    """Upload limits, served so form and backend cannot drift."""

    max_bytes: int
    allowed_mime_types: list[str]


class AkAssetOut(AkAssetDB):
    """An asset as the CMS media library shows it. ``url`` is derived from
    ``storage_key``, not stored.
    """

    url: str


class AkAssetUsage(BaseModel):
    """One place that links to an asset: an AR text field or an AK page."""

    kind: Literal["ar", "ak"]
    id: int
    label: str
    published: bool


class AkGlossaryTermIn(BaseModel):
    term: str
    definition: str

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkGlossaryTermDB(AkGlossaryTermIn):
    id: int


class AkGlossaryTermSaveIn(BaseModel):
    """A glossary term as an editor creates or changes it in the CMS."""

    term: str = Field(min_length=1, max_length=512)
    definition: str = Field(min_length=1)

    @field_validator("term", "definition")
    @classmethod
    def _single_line(cls, value: str) -> str:
        """Each term is rendered as one ``*[term]: definition`` abbreviation
        line, so a line break or a square bracket in the term would break it.
        """
        collapsed = " ".join(strip_html(value).split())
        if not collapsed:
            raise ValueError("must not be blank")
        return collapsed

    @field_validator("term")
    @classmethod
    def _no_brackets(cls, value: str) -> str:
        if "[" in value or "]" in value:
            raise ValueError("must not contain square brackets")
        return value


class AkGlossaryPageOut(BaseModel):
    path: str


class AkGlossaryTermOut(AkGlossaryTermIn):
    # slug comes from app/crud/rag_chunk.py's glossary_anchor() -- the same
    # function the RAG citation uses, so the link and the anchor can't drift.
    slug: str


class AkUrnCodeOut(BaseModel):
    """A urn prefix an editor can pick in the CMS, with the urn it would give."""

    code: str
    label: str
    count: int
    next_urn: str


class AkPageTreeNode(BaseModel):
    """One node of the page tree, returned flat.

    The navigation query returns a flat list ordered by depth and position; the
    caller assembles the tree from ``parent_id``. That keeps it a single query
    no matter how deep the tree gets.
    """

    id: int
    parent_id: int | None
    page_type: AkPageType
    slug: str
    path: str
    position: int
    depth: int
    in_navigation: bool
    hide_path: bool
    title: str | None = None
    summary: str | None = None
    is_published: bool = False

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkRelatedPageOut(BaseModel):
    """One row of a related-pages table (brok 3.4) — a vereiste/maatregel/
    hulpmiddel page plus its rol/levenscyclus/onderwerp tags, for
    ``AkRelatedPagesTable.vue``/``AkRelatedPagesSimpleTable.vue``.
    ``wetgeving`` is derived from ``urn`` server-side (``wetgeving_from_urn``)
    so the table, its filters and its export all read the same label.
    """

    id: int
    path: str
    urn: str | None = None
    title: str
    summary: str | None = None
    page_type: AkPageType
    wetgeving: str | None = None
    rol: list[str] = []
    levenscyclus: list[str] = []
    onderwerp: list[str] = []

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkPageTagsOut(BaseModel):
    """Badge data for a page: its own ``urn`` plus taxonomy terms grouped by
    axis, for the ``<!-- tags -->``/``<!-- tags-ai-act -->`` macro
    replacements (brok 3.4). AI-Act axis terms with slug
    ``niet-van-toepassing``/``uitzondering-van-toepassing`` are excluded
    server-side already — same rule ``tags.py``'s own ``replace_ai_act``
    applies, so the frontend never has to special-case those values.
    """

    urn: str | None = None
    levenscyclus: list[AkTaxonomyTermDB] = []
    rollen: list[AkTaxonomyTermDB] = []
    onderwerp: list[AkTaxonomyTermDB] = []
    soort_toepassing: list[AkTaxonomyTermDB] = []
    risicogroep: list[AkTaxonomyTermDB] = []
    rol_ai_act: list[AkTaxonomyTermDB] = []
    transparantieverplichting: list[AkTaxonomyTermDB] = []
    systeemrisico: list[AkTaxonomyTermDB] = []

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkPageWithContent(BaseModel):
    """A page plus its published revision's content, for public read access.

    ``body_html`` is the rendered result (brok 2.1) visitors should be shown;
    ``body`` (raw Markdown) is kept too for anything that still needs the
    source, e.g. a future editor. ``tags`` feeds the badge placeholders
    inside ``body_html`` (brok 3.4) — always the CURRENT page's own terms,
    so no separate endpoint is needed for it. ``meta_description`` is derived
    server-side (brok 3.7) — ``summary`` if set, else a truncated ``body_html``
    fallback — so the frontend never has to reimplement that fallback logic.
    """

    id: int
    path: str
    page_type: AkPageType
    title: str
    body: str | None
    body_html: str | None = None
    hide_toc: bool = False
    allow_excel_export: bool = False
    tags: AkPageTagsOut = AkPageTagsOut()
    meta_description: str = ""
    # True when this is a CMS "Voorbeeld op website" snapshot, not the
    # published revision -- the page shows a banner so nobody mistakes it.
    is_preview: bool = False

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkPageCmsTreeNode(AkPageTreeNode):
    """A tree node as the CMS needs it, not as a visitor needs it.

    ``AkPageTreeNode.title`` comes from the *published* revision, so a page that
    was never published has no title there — precisely the page an editor is
    looking for. Here the title falls back to the latest revision, and two extra
    flags say what the editor needs to decide what to work on next.
    """

    has_unpublished_changes: bool = False
    cms_owned: bool = False
    urn: str | None = None
    last_edited_dt: datetime | None = None
    published_dt: datetime | None = None
    child_type: AkPageType = AkPageType.PAGE


class AkPageRevisionSummary(BaseModel):
    """One entry of the revision history list — no bodies, so the history of a
    long page stays cheap to fetch.
    """

    id: int
    revision_number: int
    title: str
    edited_by: str | None = None
    edit_comment: str | None = None
    create_dt: datetime
    is_published: bool = False

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkPageForEditing(BaseModel):
    """A page as the editor opens it: metadata, the revision being edited, and
    what visitors currently see.

    ``latest_revision`` is what the editor loads into the textarea;
    ``published_revision_number`` is only there so the UI can say "you are
    editing a draft that is ahead of what is live" without a second request.
    """

    id: int
    parent_id: int | None
    path: str
    slug: str
    page_type: AkPageType
    depth: int
    position: int
    urn: str | None = None
    in_navigation: bool = True
    hide_navigation: bool = False
    hide_toc: bool = False
    hide_path: bool = False
    allow_excel_export: bool = False
    external_url: str | None = None
    cms_owned: bool = False

    latest_revision: AkPageRevisionDB | None = None
    published_revision_id: int | None = None
    published_revision_number: int | None = None

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkRevisionSaveIn(BaseModel):
    """What the CMS sends when an editor saves a draft.

    Deliberately *not* ``AkPageRevisionUpdatable``: that one carries
    ``body_html``/``rendered_dt`` so the importer can pass pre-rendered content
    straight through. Those are server-derived here — rendering happens on
    publish — and accepting them from a client would let it write arbitrary HTML
    into a page.

    ``base_revision_number`` is the revision the editor started from. If the
    stored latest has moved on, someone else saved in the meantime and the
    request is rejected with 409 instead of silently burying their work.
    """

    title: PlainText
    summary: PlainText | None = None
    toelichting: PlainText | None = None
    body: str | None = None
    edit_comment: PlainText | None = Field(default=None, max_length=1024)
    base_revision_number: int

    model_config = ConfigDict(extra="forbid")


class AkPreviewLinkIn(BaseModel):
    """The editor's current text, to be shown on the public site in its real
    layout ("Voorbeeld op website"). Unsaved text is the point, so this carries
    the content rather than a revision id.
    """

    title: PlainText = ""
    body: str = ""

    model_config = ConfigDict(extra="forbid")


class AkPublishIn(BaseModel):
    """Which revision to make live. Explicit rather than "publish the latest":
    the editor may be looking at an older revision in the history and want that
    one back, which is the same operation as publishing forward.
    """

    revision_id: int

    model_config = ConfigDict(extra="forbid")


class AkPageCreateIn(BaseModel):
    """A new page under a chosen parent (brok 4.5).

    ``page_type`` and ``slug`` are absent on purpose. ``page_type`` is derived
    from the parent -- letting an editor choose between VEREISTE and PAGE is
    error-prone and the distinction is an implementation detail to them. The
    slug is generated from the title, and can be corrected afterwards while the
    page is still unpublished.

    ``position`` is absent too: a new page always lands last among its
    siblings, which is predictable. Putting it elsewhere is a reorder.
    """

    parent_id: int | None = None
    title: PlainText
    slug: str | None = None

    model_config = ConfigDict(extra="forbid")


class AkPageMoveIn(BaseModel):
    """Reparent and/or reposition a page.

    ``position`` is the index among the new siblings; ``None`` appends. Renaming
    goes through the same machinery (see ``AkPageRenameIn``) because it changes
    the same thing: the path of this page and of everything under it.
    """

    parent_id: int | None = None
    position: int | None = None

    model_config = ConfigDict(extra="forbid")


class AkPageRenameIn(BaseModel):
    """Change the slug -- and therefore the URL of this page and its subtree."""

    slug: str

    model_config = ConfigDict(extra="forbid")


class AkPageReorderIn(BaseModel):
    """The new sibling order under one parent, as a list of page ids."""

    parent_id: int | None = None
    ordered_ids: list[int]

    model_config = ConfigDict(extra="forbid")


class AkPageMoveResult(BaseModel):
    """What a move/rename actually did.

    ``redirects_written`` is the number of old paths that now redirect, which is
    the whole subtree and not just the page -- surfacing it lets the CMS say
    "109 URLs kept working" instead of leaving the editor to guess.
    """

    page: AkPageDB
    redirects_written: int = 0


class AkPageDeletePreview(BaseModel):
    """What disappears if this page is deleted. ``ON DELETE CASCADE`` is silent,
    so the UI has to say it out loud before asking to confirm.
    """

    page_id: int
    title: str | None = None
    path: str
    descendant_count: int = 0


class AkPageUnpublishPreview(BaseModel):
    """What goes offline if this page is unpublished. An unpublish always takes
    the whole subtree with it (see ``unpublish_subtree``'s docstring), so the
    confirmation has to say that out loud too, the same way delete does.
    """

    page_id: int
    title: str | None = None
    path: str
    published_descendant_count: int = 0


class AkSitemapEntryOut(BaseModel):
    """One AK page's contribution to ``sitemap.xml`` (brok 3.7): its path and
    the last time its published content changed.
    """

    path: str
    lastmod: datetime

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkExportRevision(BaseModel):
    title: str
    summary: str | None = None
    toelichting: str | None = None
    body: str | None = None
    body_html: str | None = None

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class AkExportTermRef(BaseModel):
    taxonomy_type: AkTaxonomyType
    slug: str


class AkExportPage(BaseModel):
    """A page keyed by ``path`` instead of ``id``, so the export can be loaded
    into a database whose ids differ. ``revision`` is ``None`` for an
    unpublished ancestor that is only there to hold the tree together.
    """

    path: str
    parent_path: str | None = None
    page_type: AkPageType
    slug: str
    position: int = 0
    urn: str | None = None
    in_navigation: bool = True
    hide_navigation: bool = False
    hide_toc: bool = False
    hide_path: bool = False
    allow_excel_export: bool = False
    external_url: str | None = None
    cms_owned: bool = False
    revision: AkExportRevision | None = None
    terms: list[AkExportTermRef] = []
    sources: list[AkPageSourceUpdatable] = []
    exceptions: list[AkPageExceptionUpdatable] = []


class AkExportTerm(BaseModel):
    taxonomy_type: AkTaxonomyType
    slug: str
    label: str
    position: int = 0
    page_path: str | None = None


class AkExportRelation(BaseModel):
    from_path: str
    to_path: str
    relation_type: AkPageType


class AkExportRedirect(BaseModel):
    old_path: str
    page_path: str
    reason: AkPageRedirectReason


class AkExportAsset(AkAssetUpdatable):
    storage_key: str
    original_path: str
    filename: str
    mime_type: str
    width: int | None = None
    height: int | None = None
    byte_size: int
    alt_text_needs_review: bool = False
    source_url: str | None = None
    page_count: int | None = None
    content_sha256: str | None = None


class AkExport(BaseModel):
    """Everything a visitor can see of the Algoritmekader, in one document.

    Published content only, and only the assets a published AK page or a
    published AR text actually shows.
    """

    pages: list[AkExportPage]
    taxonomy_terms: list[AkExportTerm]
    relations: list[AkExportRelation]
    redirects: list[AkExportRedirect]
    glossary: list[AkGlossaryTermIn]
    assets: list[AkExportAsset]


class AkPageClassification(BaseModel):
    """A vereiste/maatregel/hulpmiddel's row data for the CMS "Classificatie"
    card: which axes and relation types apply to its page type, and what is
    currently assigned. Not revisioned -- a change is live immediately.
    """

    page_id: int
    page_type: AkPageType
    urn: str | None = None
    wetgeving: str | None = None
    axes: list[AkTaxonomyType] = []
    relation_types: list[AkPageType] = []
    term_ids: list[int] = []
    relations: dict[AkPageType, list[int]] = {}


class AkTableLocation(BaseModel):
    """One list table on a published page and the rule that fills it: every
    published page of ``page_type``, optionally only those with one label or
    one outgoing link. Lets the CMS say in which tables a page appears.
    """

    page_id: int
    page_title: str
    page_path: str
    page_type: AkPageType
    scope_kind: Literal["none", "taxonomy", "relation"] = "none"
    taxonomy_type: AkTaxonomyType | None = None
    taxonomy_value: str | None = None
    relation_target_path: str | None = None


ChangeablePageType = Literal[
    AkPageType.PAGE, AkPageType.VEREISTE, AkPageType.MAATREGEL, AkPageType.HULPMIDDEL
]


class AkPageTypeIn(BaseModel):
    page_type: ChangeablePageType

    model_config = ConfigDict(extra="forbid")


class AkPageMetadataIn(AkPageUpdatable):
    page_type: ChangeablePageType | None = None


class AkLinkedPage(BaseModel):
    page_id: int
    title: str
    page_type: AkPageType


class AkPageTypeChangePreview(BaseModel):
    """What changing a page's type does, before it is done. The change itself
    applies exactly this, so what the editor confirmed is what happens.
    """

    page_id: int
    from_type: AkPageType
    to_type: AkPageType
    is_published: bool
    removed_terms: list[AkTaxonomyTermDB] = []
    removed_relations: list[AkLinkedPage] = []
    removed_incoming: list[AkLinkedPage] = []
    kept_incoming: list[AkLinkedPage] = []
    urn_cleared: str | None = None
    in_navigation_before: bool
    in_navigation_after: bool
    parent_title: str | None = None
    parent_child_type_before: AkPageType | None = None
    parent_child_type_after: AkPageType | None = None


class AkPageTermsIn(BaseModel):
    """The complete set of terms a page should carry; anything not listed is removed."""

    term_ids: list[int]


class AkPageRelationsIn(BaseModel):
    """The complete set of pages of ``relation_type`` this page points at."""

    relation_type: AkPageType
    to_page_ids: list[int]


class AkSearchSnippetPart(BaseModel):
    text: str
    match: bool

    model_config = ConfigDict(from_attributes=True)


class AkSearchResult(BaseModel):
    title: str
    path: str
    url: str
    page_type: str | None = None
    source_type: str
    section: str | None = None
    snippet: list[AkSearchSnippetPart]
    extra_matches: int = 0

    model_config = ConfigDict(from_attributes=True)


class AkSearchResponse(BaseModel):
    results: list[AkSearchResult]
    semantic: bool


class AkSearchSuggestion(BaseModel):
    title: str
    path: str

    model_config = ConfigDict(from_attributes=True)
