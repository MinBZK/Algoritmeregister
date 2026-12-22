from collections.abc import Sequence

from sqlalchemy import delete, func, literal, select
from sqlalchemy.orm import Session, aliased

from app import models, schemas

from .index import IRepository


class ArContentRepository(IRepository[schemas.ArContentGroupIn, schemas.ArContentGroupDB]):
    """Data access for the flat, multilingual AR static-content model.

    Anchored on :class:`models.ArContentGroup` for ``get_all()``/``add()``
    (the ``IRepository`` contract), with additional methods for the
    field/revision layers underneath — the same shape as ``AkPageRepository``
    is anchored on ``AkPage``.
    """

    def __init__(self, session: Session):
        self.session = session

    def get_all(self) -> list[schemas.ArContentGroupDB]:
        stmt = select(models.ArContentGroup).order_by(models.ArContentGroup.group_key)
        return [
            schemas.ArContentGroupDB.model_validate(group)
            for group in self.session.scalars(stmt).all()
        ]

    def add(self, item: schemas.ArContentGroupIn) -> schemas.ArContentGroupDB:
        group = models.ArContentGroup(**item.model_dump())
        self.session.add(group)
        self.session.flush()

        return schemas.ArContentGroupDB.model_validate(group)

    def get_group_by_key(self, group_key: str) -> schemas.ArContentGroupDB | None:
        stmt = select(models.ArContentGroup).where(models.ArContentGroup.group_key == group_key)
        group = self.session.scalars(stmt).one_or_none()

        return schemas.ArContentGroupDB.model_validate(group) if group else None

    def add_field(self, item: schemas.ArContentFieldIn) -> schemas.ArContentFieldDB:
        field = models.ArContentField(**item.model_dump())
        self.session.add(field)
        self.session.flush()

        return schemas.ArContentFieldDB.model_validate(field)

    def get_field(
        self, group_id: int, field_key: str, language: str
    ) -> schemas.ArContentFieldDB | None:
        stmt = select(models.ArContentField).where(
            models.ArContentField.group_id == group_id,
            models.ArContentField.field_key == field_key,
            models.ArContentField.language == language,
        )
        field = self.session.scalars(stmt).one_or_none()

        return schemas.ArContentFieldDB.model_validate(field) if field else None

    def add_revision(
        self, field_id: int, body: str, edited_by: str | None = None
    ) -> schemas.ArContentRevisionDB:
        revision = models.ArContentRevision(
            field_id=field_id,
            revision_number=self._next_revision_number(field_id),
            body=body,
            edited_by=edited_by,
        )
        self.session.add(revision)
        self.session.flush()

        return schemas.ArContentRevisionDB.model_validate(revision)

    def _next_revision_number(self, field_id: int) -> int:
        stmt = select(func.coalesce(func.max(models.ArContentRevision.revision_number), 0) + 1)
        stmt = stmt.where(models.ArContentRevision.field_id == field_id)

        return self.session.scalar(stmt) or 1

    def publish_revision(self, field_id: int, revision_id: int) -> None:
        field = self.session.get(models.ArContentField, field_id)
        if field is not None:
            field.published_revision_id = revision_id
            self.session.flush()

    def get_published_content(self) -> list[schemas.ArContentFieldDB]:
        """Every field with a live revision — the basis for the future
        ``GET /api/static-content`` (brok 2.6, not built here).
        """
        stmt = select(models.ArContentField).where(
            models.ArContentField.published_revision_id.is_not(None)
        )
        return [
            schemas.ArContentFieldDB.model_validate(field) for field in self.session.scalars(stmt)
        ]

    def get_group(self, group_id: int) -> schemas.ArContentGroupDB | None:
        group = self.session.get(models.ArContentGroup, group_id)
        return schemas.ArContentGroupDB.model_validate(group) if group else None

    def update_group(
        self, group_id: int, description: str | None
    ) -> schemas.ArContentGroupDB | None:
        group = self.session.get(models.ArContentGroup, group_id)
        if group is None:
            return None
        group.description = description
        self.session.flush()
        return schemas.ArContentGroupDB.model_validate(group)

    def delete_group(self, group_id: int) -> None:
        """Unconditional -- cascades to fields and their revisions via the
        existing FKs. The "may not delete a non-empty group" rule is
        enforced by the controller (via ``count_fields_for_group``), not
        here: this repository stays mechanical, same split of
        responsibility as ``ak_page.py``'s controller-level checks.
        """
        self.session.execute(
            delete(models.ArContentGroup).where(models.ArContentGroup.id == group_id)
        )
        self.session.flush()

    def count_fields_for_group(self, group_id: int) -> int:
        stmt = select(func.count()).where(models.ArContentField.group_id == group_id)
        return self.session.scalar(stmt) or 0

    def get_field_by_id(self, field_id: int) -> schemas.ArContentFieldDB | None:
        field = self.session.get(models.ArContentField, field_id)
        return schemas.ArContentFieldDB.model_validate(field) if field else None

    def delete_field(self, field_id: int) -> None:
        """Cascades to ``ArContentRevision`` via the existing FK
        (``ondelete="cascade"``)."""
        self.session.execute(
            delete(models.ArContentField).where(models.ArContentField.id == field_id)
        )
        self.session.flush()

    def get_latest_revision(self, field_id: int) -> schemas.ArContentRevisionDB | None:
        stmt = (
            select(models.ArContentRevision)
            .where(models.ArContentRevision.field_id == field_id)
            .order_by(models.ArContentRevision.revision_number.desc())
            .limit(1)
        )
        revision = self.session.scalars(stmt).first()
        return schemas.ArContentRevisionDB.model_validate(revision) if revision else None

    def get_revision_by_id(self, revision_id: int) -> schemas.ArContentRevisionDB | None:
        revision = self.session.get(models.ArContentRevision, revision_id)
        return schemas.ArContentRevisionDB.model_validate(revision) if revision else None

    def list_revisions(self, field_id: int) -> list[schemas.ArContentRevisionSummary]:
        """Revision history, newest first. Bodies are left out on purpose,
        same reasoning as ``AkPageRepository.list_revisions``.
        """
        field = self.session.get(models.ArContentField, field_id)
        published_id = field.published_revision_id if field is not None else None

        revision = models.ArContentRevision
        stmt = (
            select(
                revision.id,
                revision.revision_number,
                revision.edited_by,
                revision.create_dt,
                (revision.id == published_id).label("is_published")
                if published_id is not None
                else literal(False).label("is_published"),
            )
            .where(revision.field_id == field_id)
            .order_by(revision.revision_number.desc())
        )
        return [
            schemas.ArContentRevisionSummary.model_validate(row)
            for row in self.session.execute(stmt)
        ]

    def get_overview(self) -> list[schemas.ArContentOverviewRow]:
        """Everything the list screen needs in one call — nl-only (v1 scope,
        see the internal design notes "Scoping 4.4"), one row per
        (group, field) pair rather than a nested per-language structure.
        """
        latest = (
            select(
                models.ArContentRevision.field_id,
                func.max(models.ArContentRevision.revision_number).label("latest_number"),
            )
            .group_by(models.ArContentRevision.field_id)
            .subquery()
        )
        published = aliased(models.ArContentRevision)

        field = models.ArContentField
        group = models.ArContentGroup
        stmt = (
            select(
                field.id.label("field_id"),
                group.id.label("group_id"),
                group.group_key,
                field.field_key,
                field.published_revision_id,
                published.revision_number.label("published_number"),
                latest.c.latest_number,
            )
            .join(group, group.id == field.group_id)
            .outerjoin(published, published.id == field.published_revision_id)
            .outerjoin(latest, latest.c.field_id == field.id)
            .where(field.language == "nl")
            .order_by(group.group_key, field.field_key)
        )

        rows = []
        for row in self.session.execute(stmt):
            # has_unpublished_changes: a later revision exists than the one
            # (if any) that's currently live -- same definition as AK's
            # get_cms_tree().
            has_unpublished_changes = row.latest_number is not None and (
                row.published_revision_id is None or row.published_number != row.latest_number
            )
            rows.append(
                schemas.ArContentOverviewRow(
                    field_id=row.field_id,
                    group_id=row.group_id,
                    group_key=row.group_key,
                    field_key=row.field_key,
                    is_published=row.published_revision_id is not None,
                    has_unpublished_changes=has_unpublished_changes,
                )
            )
        return rows

    def get_published_content_tree(
        self,
        groups: Sequence[str] | None = None,
        exclude_groups: Sequence[str] | None = None,
    ) -> dict[str, dict[str, dict[str, str]]]:
        """Builds ``{lang: {group_key: {field_key: body}}}`` directly — the
        shape ``GET /api/static-content`` needs (``StaticContentJson``).
        Dutch is the permanent end state
        for AR text, not a migration step (see "Scoping 4.4").

        ``groups`` narrows the tree to those group keys, ``exclude_groups``
        drops them. The frontend embeds this whole tree in the SSR payload of
        every page it renders, so it excludes the groups only one page reads —
        release notes and the FAQ together were 76% of the payload.
        """
        field = models.ArContentField
        group = models.ArContentGroup
        revision = models.ArContentRevision
        stmt = (
            select(field.language, group.group_key, field.field_key, revision.body)
            .join(group, group.id == field.group_id)
            .join(revision, revision.id == field.published_revision_id)
            .where(field.published_revision_id.is_not(None))
        )
        if groups is not None:
            stmt = stmt.where(group.group_key.in_(groups))
        if exclude_groups:
            stmt = stmt.where(group.group_key.not_in(exclude_groups))

        tree: dict[str, dict[str, dict[str, str]]] = {"nl": {}}
        for language, group_key, field_key, body in self.session.execute(stmt):
            tree.setdefault(language, {}).setdefault(group_key, {})[field_key] = body
        return tree

    def find_fields_linking_to(self, url: str) -> list[tuple[int, str, str, bool]]:
        """``(field_id, group_key, field_key, published)`` for every field whose
        live or newest revision contains ``url``.
        """
        field = models.ArContentField
        group = models.ArContentGroup
        revision = models.ArContentRevision
        newest = (
            select(func.max(revision.id))
            .where(revision.field_id == field.id)
            .correlate(field)
            .scalar_subquery()
        )
        stmt = (
            select(
                field.id,
                group.group_key,
                field.field_key,
                revision.id == field.published_revision_id,
            )
            .join(group, group.id == field.group_id)
            .join(revision, revision.field_id == field.id)
            .where(
                revision.body.contains(url, autoescape=True),
                (revision.id == field.published_revision_id) | (revision.id == newest),
            )
        )
        found: dict[int, tuple[int, str, str, bool]] = {}
        for field_id, group_key, field_key, is_published in self.session.execute(stmt):
            previous = found.get(field_id)
            found[field_id] = (
                field_id,
                group_key,
                field_key,
                bool(is_published) or bool(previous and previous[3]),
            )
        return sorted(found.values(), key=lambda row: (row[1], row[2]))
