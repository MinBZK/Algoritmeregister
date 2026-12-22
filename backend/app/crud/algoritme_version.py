import logging
from collections import Counter, defaultdict
from datetime import UTC, datetime

from dateutil.relativedelta import relativedelta
from pydantic import ValidationError
from sqlalchemy import (
    ColumnElement,
    Numeric,
    and_,
    cast,
    desc,
    exists,
    false,
    func,
    not_,
    or_,
    select,
    text,
    update,
)
from sqlalchemy import types as sa_types
from sqlalchemy.dialects.postgresql import JSONB, array
from sqlalchemy.orm import Session, selectinload

from app import models, schemas
from app.core.org_type_mapping import org_type_mapping
from app.core.publication_standard import publication_standard
from app.middleware.authorisation.schemas import State
from app.models.algoritme_version import AlgoritmeVersion
from app.schemas.algoritme_version import AlgoritmeVersionEarliestPublish, FilterData
from app.schemas.misc import (
    ImpactAssessments,
    ImpacttoetsenGrouping,
    Language,
    OperationEnum,
    OrgType,
    reverse_impact_assessment_titles_mapping,
    standard_impact_assessment_titles_mapping,
)
from app.services.algoritme_version import (
    db_list_to_python_list_schema,
)
from app.utils.config_load import collect_structure_data, get_ttl_hash

from .index import IRepository

logger = logging.getLogger(__name__)


def _permitted_values(field_name: str) -> list[str]:
    """Permitted values for a field of the preferred metadata standard, in the order
    declared in ``app/schemas/config/<version>.json`` — the single source of truth for
    the enum options (e.g. ``status``, ``publication_category``)."""
    schemas_by_version, _ = collect_structure_data(get_ttl_hash())
    version = publication_standard["preferredVersion"]
    return schemas_by_version[version][field_name].permitted_values or []


def _stored_values_by_canonical(order: list[str]) -> dict[str, str]:
    """Map each canonical (Dutch) permitted value to the string actually stored.

    Callers key their per-value counts on the canonical ``permitted_values`` order,
    which the frontend matches on.
    """
    return {value: value for value in order}


def process_impact_assessment_filters(
    impact_assessments_by_algo: list[list[ImpacttoetsenGrouping] | None], lang: Language
) -> list[FilterData]:
    """Processes the impact assessment filters to remove duplicates and return a list of strings."""
    ia_filter_data: list[FilterData] = []

    # Counts and removes the amount of entries without any impact assessments.
    algo_ia_data_not_none = [ia for ia in impact_assessments_by_algo if ia is not None]
    count_with_none = len(impact_assessments_by_algo) - len(algo_ia_data_not_none)
    if count_with_none > 0:
        ia_filter_data.append(
            FilterData(
                label=standard_impact_assessment_titles_mapping[lang][ImpactAssessments.NONE],
                key=ImpactAssessments.NONE,
                count=count_with_none,
            )
        )

    # Counts the standard Impact Assessments.
    standard_ia_counts = dict.fromkeys(standard_impact_assessment_titles_mapping[lang].keys(), 0)
    total_other_ias = 0

    reverse_map = reverse_impact_assessment_titles_mapping[lang]

    for ia_data in algo_ia_data_not_none:
        # 'OTHER' can occur twice in one algorithm, but we only count it max once.
        other_ias_found = False
        for ia in ia_data:
            enum_key = reverse_map.get(ia["title"])
            if enum_key:
                standard_ia_counts[enum_key] += 1
            elif not other_ias_found:
                total_other_ias += 1
                other_ias_found = True

    # Merge explicit {"title": "Geen"} JSON entries into the null bucket to avoid
    # a duplicate "Geen" filter option alongside the one produced by count_with_none.
    count_with_none += standard_ia_counts.pop(ImpactAssessments.NONE, 0)

    for enum_key, count in standard_ia_counts.items():
        if count > 0:
            ia_filter_data.append(
                FilterData(
                    label=standard_impact_assessment_titles_mapping[lang][enum_key],
                    key=enum_key,
                    count=count,
                )
            )

    # 'Other' are the leftovers, the ones not caught by standard Impact Assessments.
    if total_other_ias > 0:
        ia_filter_data.append(
            FilterData(
                label=standard_impact_assessment_titles_mapping[lang][ImpactAssessments.OTHER],
                key=schemas.ImpactAssessments.OTHER,
                count=total_other_ias,
            )
        )

    ia_filter_data.sort(key=lambda x: (-x.count, x.label))
    return ia_filter_data


# Entities the rich-text editor emits that collapse to whitespace once decoded. Only these
# matter for an emptiness test: every other entity decodes to a visible character, so it
# leaves the value non-empty either way.
_WHITESPACE_ENTITIES = r"&nbsp;|&#0*160;|&#[xX]0*[aA]0;"


def _stripped_text(col):
    """SQL mirror of the frontend's ``stripHtmlTags`` (``utils/editor.ts``).

    That helper runs the value through ``DOMParser`` and returns ``textContent.trim()``, so
    it drops tags, decodes entities and trims — including the U+00A0 that ``&nbsp;`` decodes
    to, which JavaScript's ``trim`` treats as whitespace.
    """
    without_tags = func.regexp_replace(col, "<[^>]*>", "", "g")
    decoded = func.regexp_replace(without_tags, _WHITESPACE_ENTITIES, " ", "g")
    return func.btrim(decoded, func.concat(" \t\r\n", func.chr(160)))


def _column_is_filled(col):
    """Build the SQL predicate that says "this column is filled".

    Mirrors ``isFieldFilled`` in ``frontend-beheer-2024/src/store/score.ts``, so the
    dashboard agrees with the progress bar editors see above the form:

    * strings — non-empty *after* stripping HTML. Rich-text fields keep residual markup
      such as ``<p><br></p>`` once cleared, which a bare ``<> ''`` check counted as content.
    * JSON (the ``*_grouping`` fields) — must be a non-empty array. Nothing filled in is
      written as the JSON literal ``null`` or as ``[]``, both SQL-non-NULL and so previously
      passing a bare ``IS NOT NULL`` check.
    * anything else — non-NULL.
    """
    if isinstance(col.type, sa_types.String):
        return and_(col.is_not(None), _stripped_text(col) != "")
    if isinstance(col.type, sa_types.JSON):
        as_jsonb = cast(col, JSONB)
        json_type = func.jsonb_typeof(as_jsonb)
        return and_(
            col.is_not(None),
            json_type != "null",
            # Non-arrays (object, string, number) carry content by existing.
            or_(json_type != "array", func.jsonb_array_length(as_jsonb) > 0),
        )
    return col.is_not(None)


def _completeness_fields(version: str) -> list[str]:
    """The columns that must be filled for a description of ``version`` to count as complete.

    Driven by ``score_weight`` in ``app/schemas/config/v<version>.json``: every field with a
    weight above 0. That same config is served to the form, whose progress bar sums the very
    same weights, so "alle velden ingevuld" on the dashboard means exactly the 100% an editor
    sees — there is one definition, not two that can drift.

    Versions whose fields are all weighted 0 (0.2.3 and 0.3.1, which never had a score
    configuration) yield an empty list, so those rows are never counted as complete.
    """
    schemas_by_version, _ = collect_structure_data(get_ttl_hash())
    columns = AlgoritmeVersion.__table__.columns
    return sorted(
        key
        for key, prop in schemas_by_version.get(version, {}).items()
        if prop.score_weight > 0 and key in columns
    )


# Vrije-tekstfilters van het overzicht: de zoekfunctie filtert op de exacte
# opgeslagen waarde, dus een genoemde naam wordt eerst op die waarden gelegd.
# Een exacte ministerienaam gaat voor ("Economische Zaken", niet "... en Klimaat");
# bij leveranciers staat dezelfde naam in varianten ("Centric", "Centric
# Netherlands BV", "Microsoft   "), dus daar telt een volledige woordmatch even
# zwaar als exact en wint de variant met de meeste algoritmes.
_FILTER_VALUE_SQL = {
    "provider": (
        """
        SELECT v.provider AS value, count(*) AS n FROM algoritme_version v
        WHERE v.state = :published AND v.language = :language
        GROUP BY v.provider
        """,
        1.0,
    ),
    "relatie_ministerie": (
        """
        SELECT o.relation_with_ministry AS value, count(*) AS n
        FROM algoritme_version v
        JOIN algoritme a ON a.id = v.algoritme_id
        JOIN organisation o ON o.id = a.organisation_id
        WHERE v.state = :published AND v.language = :language
        GROUP BY o.relation_with_ministry
        """,
        2.0,
    ),
}


class AlgoritmeVersionRepository(
    IRepository[schemas.AlgoritmeVersionIn, schemas.AlgoritmeVersionDB]
):
    def __init__(self, session: Session):
        self.session = session

    def get_by_id(self, id: int) -> schemas.AlgoritmeVersionDB | None:
        algoritme_version = self.session.get(
            models.AlgoritmeVersion,
            id,
            options=[
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            ],
        )
        if algoritme_version:
            return schemas.AlgoritmeVersionDB.model_validate(algoritme_version)

    def get_all(self) -> list[schemas.AlgoritmeVersionDB]:
        stmt = select(models.AlgoritmeVersion).options(
            selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                models.Algoritme.organisation
            )
        )
        algoritme_versions = self.session.scalars(stmt).all()
        return [schemas.AlgoritmeVersionDB.model_validate(a) for a in algoritme_versions]

    def get_all_published(self) -> list[schemas.AlgoritmeVersionDB]:
        stmt = (
            select(models.AlgoritmeVersion)
            .where(models.AlgoritmeVersion.state == State.PUBLISHED)
            .options(
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            )
        )
        algoritme_versions = self.session.scalars(stmt).all()
        return [
            db_list_to_python_list_schema(schemas.AlgoritmeVersionDB.model_validate(a))
            for a in algoritme_versions
        ]

    def get_all_published_first_version(self) -> list[AlgoritmeVersionEarliestPublish]:
        """
        Returns the first publication date of each published algorithm.
        """
        all_published_algos = (
            select(models.AlgoritmeVersion)
            .where(models.AlgoritmeVersion.state == State.PUBLISHED)
            .subquery()
        )

        # Subquery finds the first publication date of each published algorithm
        subquery = (
            select(
                func.min(models.ActionHistory.create_dt).label("create_dt"),
                models.AlgoritmeVersion.algoritme_id,
            )
            .join(
                models.ActionHistory,
                models.AlgoritmeVersion.id == models.ActionHistory.algoritme_version_id,
            )
            .where(
                models.ActionHistory.operation == OperationEnum.published,
                models.AlgoritmeVersion.language == Language.NLD,
                exists(
                    select(all_published_algos.c.algoritme_id).where(
                        all_published_algos.c.algoritme_id == models.AlgoritmeVersion.algoritme_id
                    )
                ),
            )
            .group_by(models.AlgoritmeVersion.algoritme_id)
            .order_by(
                func.min(models.ActionHistory.create_dt),
                models.AlgoritmeVersion.algoritme_id,
            )
            .subquery()
        )

        # This query couples all the requested data with the first publication date.
        stmt = (
            select(
                subquery.c.create_dt,
                subquery.c.algoritme_id,
                models.AlgoritmeVersion.organization,
                models.Organisation.code,
                models.Organisation.org_id,
            )
            .select_from(models.AlgoritmeVersion)
            .join(
                models.ActionHistory,
                models.AlgoritmeVersion.id == models.ActionHistory.algoritme_version_id,
            )
            .join(
                models.Algoritme,
                models.AlgoritmeVersion.algoritme_id == models.Algoritme.id,
            )
            .join(
                models.Organisation,
                models.Algoritme.organisation_id == models.Organisation.id,
            )
            .join(
                subquery,
                and_(
                    subquery.c.create_dt == models.ActionHistory.create_dt,
                    subquery.c.algoritme_id == models.AlgoritmeVersion.algoritme_id,
                ),
            )
        )
        results = self.session.execute(stmt)
        return [AlgoritmeVersionEarliestPublish.model_validate(a) for a in results]

    def _fetch_publish_retract_events(self, column, lang: Language):
        """Every publish/retract ``action_history`` event for versions in ``lang``, with the
        mutable column's value and owning ``algoritme_id`` alongside, oldest first.
        """
        stmt = (
            select(
                models.ActionHistory.algoritme_version_id,
                models.ActionHistory.operation,
                models.ActionHistory.create_dt,
                models.AlgoritmeVersion.algoritme_id,
                column.label("value"),
            )
            .join(
                models.AlgoritmeVersion,
                models.AlgoritmeVersion.id == models.ActionHistory.algoritme_version_id,
            )
            .where(
                models.AlgoritmeVersion.language == lang,
                models.ActionHistory.operation.in_(
                    [OperationEnum.published, OperationEnum.retracted]
                ),
            )
            .order_by(models.ActionHistory.create_dt, models.ActionHistory.id)
        )
        return self.session.execute(stmt).all()

    @staticmethod
    def _intervals_for_version(algoritme_id: int, value: str, events: list):
        """Reduce one version's chronological publish/retract events to ``[start, end)``
        publication intervals; ``end=None`` means still published.
        """
        start: datetime | None = None
        for dt, operation in events:
            if operation == OperationEnum.published:
                if start is None:
                    start = dt
            elif operation == OperationEnum.retracted and start is not None:
                yield (algoritme_id, value, start, dt)
                start = None
        if start is not None:
            yield (algoritme_id, value, start, None)

    def _build_publication_intervals(
        self, rows
    ) -> list[tuple[int, str, datetime, datetime | None]]:
        """Group events per version, then reduce each version's events to publication
        intervals -- never flattening events across an algorithm, since a stray late
        retraction of an older version must not close a newer version's interval. Rows
        without a value (legacy pre-field publications) are skipped.
        """
        events_by_version: dict[int, list] = defaultdict(list)
        version_meta: dict[int, tuple[int, str | None]] = {}
        for row in rows:
            events_by_version[row.algoritme_version_id].append((row.create_dt, row.operation))
            version_meta[row.algoritme_version_id] = (row.algoritme_id, row.value)

        intervals: list[tuple[int, str, datetime, datetime | None]] = []
        for version_id, events in events_by_version.items():
            algoritme_id, value = version_meta[version_id]
            if value is None:
                continue
            intervals.extend(self._intervals_for_version(algoritme_id, value, events))
        return intervals

    @staticmethod
    def _active_counts_at(
        intervals: list[tuple[int, str, datetime, datetime | None]], boundary: datetime
    ) -> Counter:
        """Dedupe intervals per algorithm at ``boundary``, keeping the most recently
        published one, then count by value.
        """
        active: dict[int, tuple[datetime, str]] = {}
        for algoritme_id, value, start, end in intervals:
            if start < boundary and (end is None or end >= boundary):
                current = active.get(algoritme_id)
                if current is None or start > current[0]:
                    active[algoritme_id] = (start, value)
        return Counter(value for _, value in active.values())

    def _monthly_active_counts(
        self, intervals: list[tuple[int, str, datetime, datetime | None]]
    ) -> list[tuple[str, Counter]]:
        """Walk every month from the first publication up to now, counting the active
        value per algorithm at each month boundary.
        """
        earliest = min(interval[2] for interval in intervals)
        now = datetime.now(UTC)
        cursor = earliest.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        counts_per_month: list[tuple[str, Counter]] = []
        while cursor <= now:
            boundary = cursor + relativedelta(months=1)
            month_counts = self._active_counts_at(intervals, boundary)
            counts_per_month.append((f"{cursor.month}-{cursor.year}", month_counts))
            cursor = boundary
        return counts_per_month

    def _counts_permonth_by_column(
        self, column, field_name: str, lang: Language
    ) -> list[tuple[str, list[schemas.TrendMonthlyCount]]]:
        """Reconstruct the monthly point-in-time count of published algorithms per value of a
        mutable ``algoritme_version`` column (``status`` or ``publication_category``).

        Unlike the cumulative trend charts (``create_dict``), these counts move up *and* down
        (an algorithm moves e.g. from "In ontwikkeling" to "In gebruik", is retracted, etc.).
        The history is rebuilt from ``action_history``: every metadata edit creates a new
        ``algoritme_version`` row carrying the value at that time, and publish/retract are logged
        as events. For each version we build its own publication intervals ``[published,
        retracted)``, then for each month count the distinct algorithms whose active interval
        covers the month-end, grouped by that interval's value.

        The output is keyed on the canonical (Dutch) ``permitted_values`` order — the stable
        key the frontend matches on. Returns one ``(label, data)`` pair per entry in that
        order, so callers wrap the result in their own response schema.
        """
        order = _permitted_values(field_name)
        stored_by_label = _stored_values_by_canonical(order)

        rows = self._fetch_publish_retract_events(column, lang)
        intervals = self._build_publication_intervals(rows)
        if not intervals:
            return [(label, []) for label in order]
        counts_per_month = self._monthly_active_counts(intervals)

        return [
            (
                label,
                [
                    schemas.TrendMonthlyCount(
                        date=date_id, count=month_counts.get(stored_by_label[label], 0)
                    )
                    for date_id, month_counts in counts_per_month
                ],
            )
            for label in order
        ]

    def get_status_counts_permonth(
        self, lang: Language = Language.NLD
    ) -> list[schemas.StatusTrendSeries]:
        """Monthly point-in-time count of published algorithms per ``status`` value, for
        ``lang`` (see :meth:`_counts_permonth_by_column` for the per-language semantics)."""
        return [
            schemas.StatusTrendSeries(status=label, data=data)
            for label, data in self._counts_permonth_by_column(
                models.AlgoritmeVersion.status, "status", lang
            )
        ]

    def get_pubcat_counts_permonth(
        self, lang: Language = Language.NLD
    ) -> list[schemas.PublicationCategoryTrendSeries]:
        """Monthly point-in-time count of published algorithms per ``publication_category``,
        for ``lang`` (see :meth:`_counts_permonth_by_column` for the per-language semantics)."""
        return [
            schemas.PublicationCategoryTrendSeries(category=label, data=data)
            for label, data in self._counts_permonth_by_column(
                models.AlgoritmeVersion.publication_category, "publication_category", lang
            )
        ]

    def get_organisations_first_publish_date(self) -> list[AlgoritmeVersionEarliestPublish]:
        """Return one row per organisation with the date it first published.

        Built on :meth:`get_all_published_first_version` (the same source as the
        published-descriptions trend line), reduced to the earliest publication per
        organisation. Reusing that method keeps the two lines consistent and, crucially,
        takes the earliest ``published`` action across *all* NLD versions of an algorithm —
        so an organisation whose original version was later edited/retracted still counts
        from its *first* publication, not from its current version's date. Feeds
        ``create_dict``; each returned row exposes ``create_dt``.
        """
        earliest_by_org: dict[str, AlgoritmeVersionEarliestPublish] = {}
        for algo in self.get_all_published_first_version():
            current = earliest_by_org.get(algo.org_id)
            if current is None or algo.create_dt < current.create_dt:
                earliest_by_org[algo.org_id] = algo
        return list(earliest_by_org.values())

    def get_published_by_filter(
        self,
        filter: ColumnElement[bool],
        offset: int = 0,
        limit: int = 10,
    ) -> list[schemas.AlgoritmeVersionQuery]:
        stmt = (
            select(models.AlgoritmeVersion)
            .select_from(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .join(models.Organisation)
            .order_by(desc(models.AlgoritmeVersion.create_dt))
            .where(filter, models.AlgoritmeVersion.state == State.PUBLISHED)
            .limit(limit)
            .offset(offset)
            .options(
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            )
        )
        algoritme_versions = self.session.scalars(stmt).all()
        return [
            db_list_to_python_list_schema(schemas.AlgoritmeVersionQuery.model_validate(a))
            for a in algoritme_versions
        ]

    def get_count_by_filter(self, filter: ColumnElement[bool]) -> int:
        """
        Efficiently count the number of published algorithms matching the filter.
        Uses COUNT(*) instead of fetching all records.
        """
        stmt = (
            select(func.count(models.AlgoritmeVersion.id))
            .select_from(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .join(models.Organisation)
            .where(filter, models.AlgoritmeVersion.state == State.PUBLISHED)
        )
        count = self.session.execute(stmt).scalar()
        return count or 0

    def count_published_with_filled_columns(self, columns: list[str] | None = None) -> int:
        """Count published rows where every requested column is filled.

        A column is "filled" per :func:`_column_is_filled`. Pass ``None`` or ``["*"]`` to
        count fully complete descriptions — the same computation as the progress bar above
        the form, so a row counts here exactly when an editor would see 100% there.

        The previous wildcard required every *physical* column of ``algoritme_version``,
        which made the answer structurally always 0: the table still carries fields that
        only older standards had (``iama``, ``dpia``, ``mprd``, ``department``, ``type``,
        …, filled in 0 published rows) next to technical columns (``id``, ``vector``,
        ``embedding_nfi``). Completeness is only meaningful within one standard, so each
        row is judged against :func:`_completeness_fields` for its own ``standard_version``;
        rows on a version score.ts does not cover are never complete.

        Pure SQL — no row data leaves the database.
        """
        published = (
            AlgoritmeVersion.state == State.PUBLISHED,
            AlgoritmeVersion.language == Language.NLD,
        )
        columns_by_key = AlgoritmeVersion.__table__.columns

        if columns and "*" not in columns:
            wanted = set(columns)
            filled = [_column_is_filled(c) for c in columns_by_key if c.key in wanted]
        else:
            schemas_by_version, _ = collect_structure_data(get_ttl_hash())
            per_version = [
                and_(
                    AlgoritmeVersion.standard_version == version,
                    *(_column_is_filled(columns_by_key[key]) for key in fields),
                )
                for version in schemas_by_version
                if (fields := _completeness_fields(version))
            ]
            filled = [or_(*per_version) if per_version else false()]

        stmt = select(func.count()).select_from(AlgoritmeVersion).where(*published, *filled)
        return self.session.scalar(stmt) or 0

    def best_filter_value(self, key: str, mention: str, min_score: float) -> str | None:
        """De opgeslagen waarde van ``key`` die het best op ``mention`` (kleine
        letters) past, met pg_trgm word_similarity; bij gelijke score die met de
        meeste gepubliceerde algoritmes."""
        source, exact_score = _FILTER_VALUE_SQL[key]
        stmt = text(
            f"WITH vals AS ({source}) "  # noqa: S608 -- source comes from the fixed _FILTER_VALUE_SQL
            "SELECT value, CASE WHEN lower(trim(value)) = :mention THEN :exact "
            "ELSE word_similarity(:mention, lower(value)) END AS score "
            "FROM vals WHERE value IS NOT NULL AND trim(value) <> '' "
            "ORDER BY score DESC, n DESC, value LIMIT 1"
        )
        row = self.session.execute(
            stmt,
            {
                "mention": mention,
                "exact": exact_score,
                "published": State.PUBLISHED.value,
                "language": Language.NLD.value,
            },
        ).first()
        return row.value if row is not None and row.score >= min_score else None

    def get_all_published_by_pubcat(self, lang: Language) -> list[schemas.PublicationCategoryCount]:
        stmt = (
            select(
                func.count(models.AlgoritmeVersion.algoritme_id),
                models.AlgoritmeVersion.publication_category,
            )
            .where(
                models.AlgoritmeVersion.state == State.PUBLISHED,
                models.AlgoritmeVersion.language == lang,
                cast(models.AlgoritmeVersion.standard_version, Numeric(10, 2))
                == publication_standard["preferredVersion"],
            )
            .group_by(models.AlgoritmeVersion.publication_category)
        )
        publication_categories = self.session.execute(stmt).all()
        return [
            schemas.PublicationCategoryCount(category=label, count=count)
            for count, label in publication_categories
        ]

    def get_pubcat_by_filter_by_lang(
        self, filter: ColumnElement[bool], lang: Language
    ) -> list[schemas.FilterData]:
        stmt = (
            select(
                func.count(models.AlgoritmeVersion.id),
                models.AlgoritmeVersion.publication_category,
            )
            .select_from(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .join(models.Organisation)
            .where(
                models.AlgoritmeVersion.language == lang,
                models.AlgoritmeVersion.publication_category.is_not(None),
                filter,
            )
            .group_by(models.AlgoritmeVersion.publication_category)
        )
        publication_categories = self.session.execute(stmt).all()
        publication_categories_results = [
            schemas.FilterData(label=cat[1], key=cat[1], count=cat[0])
            for cat in publication_categories
        ]
        publication_categories_results.sort(key=lambda x: x.count, reverse=True)
        return publication_categories_results

    def get_impact_assessments_by_filter_by_lang(
        self, filter: ColumnElement[bool], lang: Language
    ) -> list[schemas.FilterData]:
        stmt = (
            select(models.AlgoritmeVersion.impacttoetsen_grouping)
            .select_from(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .join(models.Organisation)
            .where(models.AlgoritmeVersion.language == lang, filter)
        )
        impact_assessments = self.session.execute(stmt).all()
        # Validation happens in a nested list, unless there is no nested list.
        validated = [
            [ImpacttoetsenGrouping(**i) for i in ia[0]] if ia[0] else None
            for ia in impact_assessments
        ]
        return process_impact_assessment_filters(validated, lang)

    def get_status_by_filter_by_lang(
        self, filter: ColumnElement[bool], lang: Language
    ) -> list[schemas.FilterData]:
        stmt = (
            select(func.count(models.AlgoritmeVersion.id), models.AlgoritmeVersion.status)
            .select_from(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .join(models.Organisation)
            .where(
                models.AlgoritmeVersion.language == lang,
                models.AlgoritmeVersion.status.is_not(None),
                filter,
            )
            .group_by(models.AlgoritmeVersion.status)
        )
        statuses = self.session.execute(stmt).all()
        status_results = [
            schemas.FilterData(label=status[1], key=status[1], count=status[0])
            for status in statuses
        ]
        status_results.sort(key=lambda x: x.count, reverse=True)
        return status_results

    def get_category_by_filter_by_lang(
        self, filter: ColumnElement[bool], lang: Language
    ) -> list[schemas.FilterData]:
        stmt = (
            select(models.AlgoritmeVersion.category, func.count(models.AlgoritmeVersion.id))
            .join(models.Algoritme)
            .join(models.Organisation)
            .where(
                models.AlgoritmeVersion.language == lang,
                models.AlgoritmeVersion.category.is_not(None),
                filter,
            )
            .group_by(models.AlgoritmeVersion.category)
            .order_by(func.count(models.AlgoritmeVersion.id).desc())
        )
        rows = self.session.execute(stmt).all()
        counter = Counter()
        for category_str, category_count in rows:
            if not category_str:
                continue
            # Parse string like {A,"B"} into list ['A', 'B']
            category_str = category_str.strip("{}")
            category_parts = [
                category_part.strip(' "') for category_part in category_str.split(",")
            ]

            for category_part in category_parts:
                if category_part:
                    counter[category_part] += category_count
        return [
            schemas.FilterData(label=category, key=category, count=category_count)
            for category, category_count in counter.most_common()
        ]

    def get_provider_by_filter_by_lang(
        self, filter: ColumnElement[bool], lang: Language
    ) -> list[schemas.FilterData]:
        stmt = (
            select(models.AlgoritmeVersion.provider, func.count(models.AlgoritmeVersion.id))
            .join(models.Algoritme)
            .join(models.Organisation)
            .where(
                models.AlgoritmeVersion.language == lang,
                models.AlgoritmeVersion.provider.is_not(None),
                func.length(models.AlgoritmeVersion.provider) <= 30,
                func.trim(models.AlgoritmeVersion.provider) != "",
                filter,
            )
            .group_by(models.AlgoritmeVersion.provider)
            .order_by(
                func.count(models.AlgoritmeVersion.id).desc(),
                models.AlgoritmeVersion.provider.asc(),
            )
        )
        results = self.session.execute(stmt).all()
        return [
            schemas.FilterData(label=provider, key=provider, count=count)
            for provider, count in results
        ]

    def get_open_source_by_filter_by_lang(
        self, filter: ColumnElement[bool], lang: Language
    ) -> list[schemas.FilterData]:
        has_source_code_link = and_(
            models.AlgoritmeVersion.publiccode.is_not(None),
            func.trim(models.AlgoritmeVersion.publiccode) != "",
        )
        stmt = (
            select(has_source_code_link, func.count(models.AlgoritmeVersion.id))
            .select_from(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .join(models.Organisation)
            .where(models.AlgoritmeVersion.language == lang, filter)
            .group_by(has_source_code_link)
        )
        rows = self.session.execute(stmt).all()
        results = [
            schemas.FilterData(key=str(is_open).lower(), label=str(is_open).lower(), count=count)
            for is_open, count in rows
        ]
        results.sort(key=lambda x: x.key != "true")
        return results

    def get_relatie_ministerie_by_filter_by_lang(
        self, filter: ColumnElement[bool], lang: Language
    ) -> list[schemas.FilterData]:
        """Returns filter options for the relatie_ministerie sidebar filter.

        Groups published algorithms by their organisation's relation_with_ministry value
        and looks up the translated ministry name from OrganisationDetails for the given language.
        """
        ministry_names = (
            select(
                models.Organisation.official_name_without_type,
                models.OrganisationDetails.name,
            )
            .join(models.OrganisationDetails)
            .where(
                models.OrganisationDetails.language == lang,
                func.string_to_array(models.Organisation.roo_type, ";").op("&&")(
                    array([org_type_mapping[Language.NLD][OrgType.ministerie]])
                ),
            )
            .subquery()
        )
        stmt = (
            select(
                func.count(models.AlgoritmeVersion.id),
                models.Organisation.relation_with_ministry,
                ministry_names.c.name,
            )
            .select_from(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .join(models.Organisation)
            .outerjoin(
                ministry_names,
                ministry_names.c.official_name_without_type
                == models.Organisation.relation_with_ministry,
            )
            .where(
                models.AlgoritmeVersion.language == lang,
                models.Organisation.relation_with_ministry.is_not(None),
                filter,
            )
            .group_by(models.Organisation.relation_with_ministry, ministry_names.c.name)
        )
        rows = self.session.execute(stmt).all()
        results = [
            schemas.FilterData(label=full_name or ministry, key=ministry, count=count)
            for count, ministry, full_name in rows
        ]
        results.sort(key=lambda x: x.count, reverse=True)
        return results

    def get_latest_by_lars_by_lang(
        self, lars: str, lang: Language
    ) -> schemas.AlgoritmeVersionDB | None:
        stmt = (
            select(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .where(
                models.Algoritme.lars == lars,
                models.AlgoritmeVersion.language == lang,
            )
            .order_by(desc(models.AlgoritmeVersion.create_dt))
            .options(
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            )
        )
        latest_algo = self.session.scalars(stmt).first()
        if latest_algo:
            latest_algo = schemas.AlgoritmeVersionDB.model_validate(latest_algo)
            return db_list_to_python_list_schema(latest_algo)

    def get_algoritme_ids_by_filter(self, filter: ColumnElement[bool]) -> list[int]:
        """Algorithms whose published version matches a search filter, joined
        the same way as :meth:`get_published_by_filter`.
        """
        stmt = (
            select(models.AlgoritmeVersion.algoritme_id)
            .join(models.Algoritme)
            .join(models.Organisation)
            .where(filter, models.AlgoritmeVersion.state == State.PUBLISHED)
        )
        return list(self.session.scalars(stmt).all())

    def get_published_by_lang(
        self, lang: Language, algoritme_ids: list[int] | None = None
    ) -> list[schemas.AlgoritmeVersionDB]:
        join_clause = and_(
            models.ActionHistory.algoritme_version_id == models.AlgoritmeVersion.id,
            models.ActionHistory.operation == schemas.OperationEnum.published,
        )
        selection = (
            [models.AlgoritmeVersion.algoritme_id.in_(algoritme_ids)]
            if algoritme_ids is not None
            else []
        )
        stmt = (
            select(models.AlgoritmeVersion, models.ActionHistory.create_dt)
            .join(models.ActionHistory, onclause=join_clause)
            .where(
                models.AlgoritmeVersion.language == lang,
                models.AlgoritmeVersion.state == State.PUBLISHED,
                *selection,
            )
            .order_by(
                desc(models.AlgoritmeVersion.algoritme_id),
                desc(models.AlgoritmeVersion.create_dt),
            )
            .options(
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            )
        )
        published_algoritmes = self.session.execute(stmt).all()
        results = []
        for alg_ver, publication_dt in published_algoritmes:
            try:
                validated = schemas.AlgoritmeVersionDB.model_validate(
                    alg_ver, from_attributes=True
                ).model_copy(update={"publication_dt": publication_dt})
                results.append(db_list_to_python_list_schema(validated))
            except ValidationError as e:
                lars = alg_ver.algoritme.lars if alg_ver.algoritme else "unknown"
                logger.warning(
                    "Skipping algoritme_version id=%s (lars=%s): %s",
                    alg_ver.id,
                    lars,
                    e,
                )
        return results

    def get_all_published_versions_by_lang(
        self, lang: Language, algoritme_ids: list[int] | None = None
    ) -> list[schemas.AlgoritmeVersionPublishHistory]:
        """Return all published algoritme versions by language; with
        ``algoritme_ids``, only those of these algorithms.
        """
        join_clause = and_(
            models.ActionHistory.algoritme_version_id == models.AlgoritmeVersion.id,
        )
        selection = (
            [models.AlgoritmeVersion.algoritme_id.in_(algoritme_ids)]
            if algoritme_ids is not None
            else []
        )
        stmt = (
            select(
                models.ActionHistory.create_dt,
                models.ActionHistory.operation,
                models.Algoritme.lars,
                models.AlgoritmeVersion,
                models.Organisation.org_id,
            )
            .join(models.ActionHistory, onclause=join_clause)
            .join(models.Algoritme)
            .join(
                models.Organisation,
                models.Algoritme.organisation_id == models.Organisation.id,
            )
            .where(
                models.AlgoritmeVersion.language == lang,
                models.ActionHistory.operation == schemas.OperationEnum.published,
                *selection,
            )
            .order_by(
                desc(models.AlgoritmeVersion.algoritme_id),
                desc(models.ActionHistory.create_dt),
            )
        )
        result = list(self.session.execute(stmt))
        return [
            db_list_to_python_list_schema(
                schemas.AlgoritmeVersionPublishHistory(
                    **r[3].__dict__, publication_dt=r[0], operation=r[1], lars=r[2], org_id=r[4]
                )
            )
            for r in result
        ]

    def get_latest_by_lang(self, lang: Language) -> list[schemas.AlgoritmeVersionDB]:
        latest_all_algo_summary = (
            select(
                models.AlgoritmeVersion.algoritme_id,
                func.max(models.AlgoritmeVersion.create_dt).label("max_creation_dt"),
            )
            .group_by(models.AlgoritmeVersion.algoritme_id)
            .subquery()
        )
        stmt = (
            select(models.AlgoritmeVersion)
            .join(
                latest_all_algo_summary,
                and_(
                    models.AlgoritmeVersion.algoritme_id == latest_all_algo_summary.c.algoritme_id,
                    models.AlgoritmeVersion.create_dt == latest_all_algo_summary.c.max_creation_dt,
                ),
            )
            .where(
                models.AlgoritmeVersion.language == lang,
            )
            .options(
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            )
        )
        latest_all_algoritmes = self.session.scalars(stmt).all()
        return [
            db_list_to_python_list_schema(
                schemas.AlgoritmeVersionDB.model_validate(alg, from_attributes=True)
            )
            for alg in latest_all_algoritmes
        ]

    def get_latest_by_org_by_lang(
        self, as_org: str, lang: Language
    ) -> list[schemas.AlgoritmeVersionDB]:
        """For an organisation, returns the latest versions of all algoritmebeschrijvingen under them."""
        latest_all_algoritmes_stmt = (
            select(
                models.AlgoritmeVersion.algoritme_id,
                func.max(models.AlgoritmeVersion.create_dt).label("max_creation_dt"),
            ).group_by(models.AlgoritmeVersion.algoritme_id)
        ).subquery()
        stmt = (
            select(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .join(models.Organisation)
            .join(
                latest_all_algoritmes_stmt,
                and_(
                    models.AlgoritmeVersion.algoritme_id
                    == latest_all_algoritmes_stmt.c.algoritme_id,
                    models.AlgoritmeVersion.create_dt
                    == latest_all_algoritmes_stmt.c.max_creation_dt,
                ),
            )
            .where(
                models.Organisation.org_id == as_org,
                models.AlgoritmeVersion.language == lang,
            )
            .options(
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            )
        )
        latest_org_algoritmes = self.session.scalars(stmt).all()
        return [
            db_list_to_python_list_schema(schemas.AlgoritmeVersionDB.model_validate(alg))
            for alg in latest_org_algoritmes
        ]

    def get_published_by_lars(self, lars: str) -> list[schemas.AlgoritmeVersionDB]:
        """For a lars-code, returns all published"""
        stmt = (
            select(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .where(
                models.AlgoritmeVersion.state == State.PUBLISHED,
                models.Algoritme.lars == lars,
            )
            .options(
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            )
        )
        published_alg = self.session.scalars(stmt).all()
        return [
            db_list_to_python_list_schema(schemas.AlgoritmeVersionDB.model_validate(alg))
            for alg in published_alg
        ]

    def get_published_by_lars_by_lang(
        self, lars: str, lang: Language
    ) -> schemas.AlgoritmeVersionDB | None:
        """For a lars-code, return published by language and its publication date."""
        join_clause = and_(
            models.ActionHistory.algoritme_version_id == models.AlgoritmeVersion.id,
            models.ActionHistory.operation == schemas.OperationEnum.published,
        )
        stmt = (
            select(models.AlgoritmeVersion, models.ActionHistory.create_dt)
            .join(models.Algoritme)
            .options(
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            )
            .join(models.ActionHistory, onclause=join_clause)
            .where(
                models.AlgoritmeVersion.state == State.PUBLISHED,
                models.Algoritme.lars == lars,
                models.AlgoritmeVersion.language == lang,
            )
        )
        published_alg = self.session.execute(stmt).first()
        if published_alg:
            alg_ver, publication_dt = published_alg
            validated = schemas.AlgoritmeVersionDB.model_validate(
                alg_ver, from_attributes=True
            ).model_copy(update={"publication_dt": publication_dt})
            return db_list_to_python_list_schema(validated)

    def get_published_by_org_by_lang(
        self, as_org, lang: Language
    ) -> list[schemas.AlgoritmeVersionDB]:
        """For an organisation, returns all published versions by language"""
        stmt = (
            select(models.AlgoritmeVersion)
            .where(
                models.AlgoritmeVersion.state == State.PUBLISHED,
                models.AlgoritmeVersion.owner == as_org,
                models.AlgoritmeVersion.language == lang,
            )
            .order_by(desc(models.AlgoritmeVersion.create_dt))
            .options(
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            )
        )
        published_algos = self.session.scalars(stmt).all()
        return [
            db_list_to_python_list_schema(schemas.AlgoritmeVersionDB.model_validate(alg))
            for alg in published_algos
        ]

    def get_all_versions_by_lars_by_lang(
        self, lars: str, lang: Language
    ) -> list[schemas.AlgoritmeVersionLastEdit]:
        """
        Returns all versions of an algorithm description.
        Does additional joins to determine by who and when it was last edited.
        """
        join_clause = and_(
            models.ActionHistory.algoritme_version_id == models.AlgoritmeVersion.id,
            not_(models.AlgoritmeVersion.state == State.PUBLISHED),
            or_(
                models.ActionHistory.operation == schemas.OperationEnum.created,
                models.ActionHistory.operation == schemas.OperationEnum.new_version,
            ),
        )
        stmt = (
            select(
                models.ActionHistory.user_id,
                models.ActionHistory.create_dt,
                models.Algoritme.lars,
                models.AlgoritmeVersion,
            )
            .select_from(models.AlgoritmeVersion)
            .join(models.ActionHistory, onclause=join_clause)
            .join(models.Algoritme)
            .where(
                models.Algoritme.lars == lars,
                models.AlgoritmeVersion.language == lang,
            )
            .order_by(desc(models.AlgoritmeVersion.create_dt))
            .offset(1)  # Current version is skipped
        )
        result = list(self.session.execute(stmt))
        return [
            db_list_to_python_list_schema(
                schemas.AlgoritmeVersionLastEdit(
                    **r[3].__dict__, user_id=r[0], archive_dt=r[1], lars=r[2]
                )
            )
            for r in result
        ]

    def get_all_published_versions_by_lars_by_lang(
        self, lars: str, lang: Language
    ) -> list[schemas.AlgoritmeVersionPublishHistory]:
        join_clause = and_(
            models.ActionHistory.algoritme_version_id == models.AlgoritmeVersion.id,
            models.ActionHistory.operation == schemas.OperationEnum.published,
        )
        stmt = (
            select(
                models.ActionHistory.create_dt,
                models.ActionHistory.operation,
                models.Algoritme.lars,
                models.AlgoritmeVersion,
                models.Organisation.org_id,
            )
            .select_from(models.AlgoritmeVersion)
            .join(models.ActionHistory, onclause=join_clause)
            .join(models.Algoritme)
            .join(
                models.Organisation,
                models.Algoritme.organisation_id == models.Organisation.id,
            )
            .where(
                models.Algoritme.lars == lars,
                models.AlgoritmeVersion.language == lang,
            )
            .order_by(desc(models.AlgoritmeVersion.create_dt))
        )
        result = list(self.session.execute(stmt))
        return [
            db_list_to_python_list_schema(
                schemas.AlgoritmeVersionPublishHistory(
                    **r[3].__dict__, publication_dt=r[0], operation=r[1], lars=r[2], org_id=r[4]
                )
            )
            for r in result
        ]

    def get_archive(self, org: str, lang: Language) -> list[schemas.AlgoritmeVersionLastEdit]:
        """
        Returns the most recent archived versions for all algorithm descriptions of a particular organisation.
        """
        subquery = (
            select(
                models.ActionHistory.algoritme_version_id,
                func.max(models.ActionHistory.create_dt).label("max_create_dt"),
            )
            .filter(models.ActionHistory.operation == schemas.OperationEnum.archived)
            .group_by(models.ActionHistory.algoritme_version_id)
            .subquery()
        )

        stmt = (
            select(
                models.ActionHistory.user_id,
                models.ActionHistory.create_dt,
                models.Algoritme.lars,
                models.AlgoritmeVersion,
            )
            .select_from(models.AlgoritmeVersion)
            .join(
                models.ActionHistory,
                and_(
                    models.ActionHistory.algoritme_version_id == models.AlgoritmeVersion.id,
                    models.ActionHistory.operation == schemas.OperationEnum.archived,
                    models.AlgoritmeVersion.state == State.ARCHIVED,
                ),
            )
            .join(
                subquery,
                and_(
                    subquery.c.algoritme_version_id == models.ActionHistory.algoritme_version_id,
                    subquery.c.max_create_dt == models.ActionHistory.create_dt,
                ),
            )
            .join(models.Algoritme)
            .join(models.Organisation)
            .where(
                models.Organisation.org_id == org,
                models.AlgoritmeVersion.language == lang,
            )
            .order_by(desc(models.ActionHistory.create_dt))
        )

        result = list(self.session.execute(stmt))
        return [
            db_list_to_python_list_schema(
                schemas.AlgoritmeVersionLastEdit(
                    **r[3].__dict__, user_id=r[0], archive_dt=r[1], lars=r[2]
                )
            )
            for r in result
        ]

    def add(self, item: schemas.AlgoritmeVersionIn) -> schemas.AlgoritmeVersionDB:
        algoritme_version = models.AlgoritmeVersion(**item.model_dump())
        self.session.add(algoritme_version)
        self.session.commit()
        self.session.refresh(algoritme_version, attribute_names=["algoritme"])
        self.session.refresh(algoritme_version.algoritme, attribute_names=["organisation"])

        return schemas.AlgoritmeVersionDB.model_validate(algoritme_version)

    def update_state_by_id(self, alg_id: int, target_state: State) -> None:
        stmt = (
            update(models.AlgoritmeVersion)
            .where(AlgoritmeVersion.id == alg_id)
            .values({"state": target_state})
        )
        self.session.execute(stmt)
        self.session.commit()

    def update_by_id(self, id: int, item: schemas.AlgoritmeVersionIn) -> None:
        stmt = (
            update(models.AlgoritmeVersion)
            .where(models.AlgoritmeVersion.id == id)
            .values(**item.model_dump(exclude={"create_dt"}))
        )
        self.session.execute(stmt)
        self.session.commit()

    def preview_latest_by_lars(self, lars: str) -> schemas.AlgoritmeVersionDB | None:
        # Always NLD
        latest_algo = self.get_latest_by_lars_by_lang(lars, Language.NLD)
        if not latest_algo:
            return None

        self.session.execute(
            update(models.AlgoritmeVersion)
            .where(models.AlgoritmeVersion.id == latest_algo.id)
            .values(preview_active=True)
        )
        latest_algo.preview_active = True
        return latest_algo

    def unpreview_by_lars(self, lars: str) -> models.AlgoritmeVersion | None:
        # Always NLD
        preview_algo = self.session.execute(
            select(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .where(
                models.Algoritme.lars == lars,
                models.AlgoritmeVersion.preview_active,
                models.AlgoritmeVersion.language == Language.NLD,
            )
        ).scalar_one_or_none()
        if not preview_algo:
            return

        self.session.execute(
            update(models.AlgoritmeVersion)
            .where(models.AlgoritmeVersion.id == preview_algo.id)
            .values(preview_active=False)
        )
        preview_algo.preview_active = False
        return preview_algo
