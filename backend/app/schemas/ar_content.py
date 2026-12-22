from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ArContentGroupIn(BaseModel):
    group_key: str
    description: str | None = None

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class ArContentGroupDB(ArContentGroupIn):
    id: int


class ArContentFieldIn(BaseModel):
    group_id: int
    field_key: str
    language: str
    is_html: bool = False

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class ArContentFieldDB(ArContentFieldIn):
    id: int
    published_revision_id: int | None = None


class ArContentRevisionIn(BaseModel):
    field_id: int
    body: str
    edited_by: str | None = None

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class ArContentRevisionDB(ArContentRevisionIn):
    id: int
    revision_number: int
    create_dt: datetime


class ArContentRevisionSummary(BaseModel):
    """Revision history row, no ``body`` — same reasoning as AK's
    ``AkPageRevisionSummary``: a field's history must stay cheap to list even
    if it accumulates many revisions.
    """

    id: int
    revision_number: int
    edited_by: str | None = None
    create_dt: datetime
    is_published: bool = False

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class ArContentFieldForEditing(BaseModel):
    """A field as the editor opens it — mirror of ``AkPageForEditing``, one
    per (group, field, language) since v1 is Dutch-only and a language row
    therefore already identifies a single bewerkbare eenheid.
    """

    id: int
    group_id: int
    group_key: str
    field_key: str
    language: str
    is_html: bool
    latest_revision: ArContentRevisionDB | None = None
    published_revision_id: int | None = None
    published_revision_number: int | None = None

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class ArContentOverviewRow(BaseModel):
    """One row of the list screen — nl-only, no nested per-language structure.

    ``group_id`` travels with every row (not just ``group_key``) so the CMS
    can act on a group (add a field to it, delete it) without a second
    lookup — the list screen only ever sees a group through its rows.
    """

    field_id: int
    group_id: int
    group_key: str
    field_key: str
    is_published: bool = False
    has_unpublished_changes: bool = False


class ArContentRevisionSaveIn(BaseModel):
    """What the CMS sends when an editor saves a draft.

    No title/summary/toelichting/edit_comment — ``ArContentRevision`` has
    none of those columns, unlike ``AkPageRevision``. ``base_revision_number``
    is the same optimistic-locking mechanism as ``AkRevisionSaveIn``.
    """

    body: str
    base_revision_number: int

    model_config = ConfigDict(extra="forbid")


class ArContentPublishIn(BaseModel):
    revision_id: int

    model_config = ConfigDict(extra="forbid")


class ArContentGroupCreateIn(BaseModel):
    group_key: str
    description: str | None = None

    model_config = ConfigDict(extra="forbid")


class ArContentGroupUpdateIn(BaseModel):
    """``group_key`` is deliberately absent -- see the "niet hernoembaar"
    note in the internal design notes, "Scoping 4.4": renaming it
    would silently break a `p('Groep.veld')` call site in frontend/app/,
    with no redirect mechanism to catch it the way an AK page rename has.
    """

    description: str | None = None

    model_config = ConfigDict(extra="forbid")


class ArContentFieldCreateIn(BaseModel):
    """Creates a field and its first (immediately published) revision in one
    call -- unlike AK's create_page, there is no concept of an AR field
    existing without content: the frontend's p() call site that will read it
    is already live the moment this is submitted.
    """

    field_key: str
    is_html: bool
    body: str = ""

    model_config = ConfigDict(extra="forbid")
