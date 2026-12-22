import datetime

from sqlalchemy import (
    VARCHAR,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class ArContentGroup(Base):
    """A named group of AR static-content fields (e.g. "Footer: Toegankelijkheid").

    This is the legacy text_loader system's successor: a flat, multilingual
    replacement for the JSON blob that system used to write to a PVC.
    Deliberately not a tree — the source data is language -> group -> field, three flat layers, not a
    hierarchy — and deliberately its own domain (``ar_content_`` prefix, not
    ``ak_``): these texts fill gaps in pages a developer built, unlike AK
    content which defines its own structure. See
    the internal design notes, section A2.
    """

    __tablename__ = "ar_content_group"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    group_key: Mapped[str] = mapped_column(VARCHAR(255), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(VARCHAR(1024), nullable=True)

    fields = relationship(
        "ArContentField",
        back_populates="group",
        lazy="raise_on_sql",
        foreign_keys="ArContentField.group_id",
        cascade="all, delete-orphan",
    )


class ArContentField(Base):
    """One (group, field, language) slot — e.g. ("Footer: Over", "content", "nl").

    ``language`` is a plain ``VARCHAR(3)``, not an enum: the source data
    includes ``pap`` (Papiaments) alongside ``nl``/``en``/``fy``, and an enum
    would have to be edited the moment a new language shows up. Suppressing a
    language in the public frontend or CMS is a presentation choice for later
    brokken, not a storage-layer rule.
    """

    __tablename__ = "ar_content_field"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ar_content_group.id", ondelete="cascade"), nullable=False, index=True
    )
    field_key: Mapped[str] = mapped_column(VARCHAR(255), nullable=False)
    language: Mapped[str] = mapped_column(VARCHAR(3), nullable=False)
    # Whether `body` is rich HTML (v-html on the public site) or plain text --
    # a property of where frontend/app/ renders this field, not derivable
    # from the field itself. See app.domain.ar_content.RICH_TEXT_FIELDS,
    # which is the source of truth for the ~108 migrated fields; a field
    # created later through the CMS sets this explicitly at creation time.
    is_html: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Same circular-FK situation as AkPage/AkPageRevision: this table and
    # ar_content_revision reference each other, so use_alter defers the FK.
    published_revision_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("ar_content_revision.id", ondelete="set null", use_alter=True),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "group_id", "field_key", "language", name="ar_content_field_group_key_lang_uc"
        ),
    )

    group = relationship(
        "ArContentGroup", back_populates="fields", lazy="raise_on_sql", foreign_keys=[group_id]
    )
    revisions = relationship(
        "ArContentRevision",
        back_populates="field",
        lazy="raise_on_sql",
        foreign_keys="ArContentRevision.field_id",
        order_by="ArContentRevision.revision_number",
        cascade="all, delete-orphan",
    )
    published_revision = relationship(
        "ArContentRevision",
        lazy="raise_on_sql",
        foreign_keys=[published_revision_id],
        post_update=True,
    )


class ArContentRevision(Base):
    """One saved state of a field's content.

    ``body`` is HTML, not markdown: the public frontend already renders these
    texts with ``v-html`` (``frontend/app/composables/useTextLoader.ts``), and
    ``vue/no-v-html`` is deliberately disabled there. That makes sanitisation
    an explicit CMS responsibility at save time (D3) — out of scope for this
    storage layer.
    """

    __tablename__ = "ar_content_revision"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    field_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ar_content_field.id", ondelete="cascade"), nullable=False, index=True
    )
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)

    body: Mapped[str] = mapped_column(Text, nullable=False)

    edited_by: Mapped[str | None] = mapped_column(VARCHAR(255), nullable=True)
    create_dt: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("field_id", "revision_number", name="ar_content_revision_number_uc"),
    )

    field = relationship(
        "ArContentField",
        back_populates="revisions",
        lazy="raise_on_sql",
        foreign_keys=[field_id],
    )
