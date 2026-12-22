from sqlalchemy import (
    ColumnElement,
    Subquery,
    and_,
    case,
    delete,
    desc,
    func,
    literal,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import array
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app import models, schemas
from app.core.org_type_mapping import (
    get_orgtypes_from_roo_type,
    org_type_mapping,
)
from app.middleware.authorisation.schemas import State
from app.models.organisation import Organisation
from app.schemas.algoritme_version import FilterData
from app.schemas.misc import (
    Language,
    OrganisationCluster,
    OrgType,
    RelationWithMinistry,
    SortOption,
)
from app.schemas.organization import (
    NationalOrganisationsCount,
    NationalOrganisationsCountDashboard,
    OrganisationChildRelationResponse,
    OrganisationNameMatch,
    OrganisationRelationHierarchy,
    OrganisationRelationResponse,
    OrganisationTop20,
    PublicationCategoryPerMinistryDashboard,
    ZboOrganisationCount,
)

from .algoritme_version import _permitted_values, _stored_values_by_canonical
from .index import IRepository

# Een exacte naam (in welke naamkolom ook) weegt 2, een deel van een naam telt met
# word_similarity: "Den Haag" vindt Gemeente Den Haag, "Politie" de Politie. Een
# afkorting telt alleen exact ("UWV"): "K" en "KE" lijken anders op elke naam.
_PUBLISHING_BY_NAME = text(
    """
    WITH names AS (
        SELECT o.code, o.org_id,
               coalesce(o.official_name, o.preferred_name_including_type,
                        o.official_name_with_type, o.code) AS display,
               o.abbreviation, o.type,
               unnest(ARRAY[o.official_name, o.official_name_with_type,
                            o.official_name_without_type, o.preferred_name,
                            o.preferred_name_including_type, o.alternative_name,
                            o.tooi_alternative_name]) AS name
        FROM organisation o
        WHERE EXISTS (
            SELECT 1 FROM algoritme a JOIN algoritme_version v ON v.algoritme_id = a.id
            WHERE a.organisation_id = o.id AND v.state = :published
        )
    ), scored AS (
        SELECT code, org_id, display,
               -- "gemeente Den Bosch": de afkorting is 'Den Bosch', zonder soort ervoor.
               -- De soort moet kloppen: "provincie Utrecht" is niet Gemeente Utrecht.
               max(CASE WHEN lower(name) = :mention OR lower(abbreviation) = :mention
                          OR lower(type || ' ' || abbreviation) = :mention
                        THEN 2.0
                        ELSE word_similarity(:mention, lower(name)) END) AS score
        FROM names WHERE name IS NOT NULL
        GROUP BY code, org_id, display
    )
    SELECT code, org_id, display, score FROM scored
    WHERE score >= :min_score
    ORDER BY score DESC, display
    LIMIT 5
    """
)


class OrganisationRepository(IRepository[schemas.OrganisationIn, schemas.OrganisationDB]):
    def __init__(self, session: Session):
        self.session = session

    def __del__(self):
        self.session.commit()

    def get_all(self) -> list[schemas.OrganisationDB]:
        all_orgs = self.session.execute(select(models.Organisation)).scalars().all()
        return [schemas.OrganisationDB.model_validate(one_org) for one_org in all_orgs]

    def get_register_data(self) -> dict[str, schemas.OrganisationRegisterData]:
        """Public register data per org_id, for the site-data export."""
        all_orgs = self.session.execute(select(models.Organisation)).scalars().all()
        return {
            org.org_id: schemas.OrganisationRegisterData.model_validate(org)
            for org in all_orgs
            if org.org_id
        }

    def delete_by_code(self, org_code: str) -> None:
        stmt = delete(Organisation).where(Organisation.code == org_code)
        self.session.execute(stmt)

    def delete_by_org_id(self, org_id: str) -> None:
        stmt = delete(Organisation).where(Organisation.org_id == org_id)
        self.session.execute(stmt)

    def gen_published_nl_algos(self) -> Subquery:
        # Generates algoritme_version, but only published versions (and only dutch).
        # Used to count the coupled published algorithms.
        stmt = select(models.AlgoritmeVersion).where(
            models.AlgoritmeVersion.state == State.PUBLISHED,
            models.AlgoritmeVersion.language == Language.NLD,
        )
        return stmt.subquery()

    def gen_all_org_counts(self, published_nl_algos) -> Subquery:
        # Generates an overview for number of published algorithms for all organisations.
        stmt = (
            select(
                models.Organisation.code,
                models.Organisation.org_id,
                func.count(published_nl_algos.c.algoritme_id).label("count"),
            )
            .select_from(models.Organisation)
            .join(models.Algoritme, isouter=True)
            .join(
                published_nl_algos,
                published_nl_algos.c.algoritme_id == models.Algoritme.id,
                isouter=True,
            )
            .group_by(models.Organisation.code, models.Organisation.org_id)
        )
        return stmt.subquery()

    def gen_organisation_details_lang(
        self, lang: Language, filter_clause: ColumnElement[bool] | None = None
    ) -> Subquery:
        # Used to get the name of the organisation, but only in the requested language.
        stmt = select(models.OrganisationDetails).where(models.OrganisationDetails.language == lang)
        if filter_clause is not None:
            stmt = stmt.where(filter_clause)
        return stmt.subquery()

    def gen_conditional_org_counts(
        self,
        all_org_counts,
        organisation_details_lang,
        published=False,
        include_children=False,
    ) -> Select:
        """
        Builds a selectable query returning organisations with a computed algorithm count.

        - If include_children=False:
          count = number of algorithms directly linked to the organisation.
        - If include_children=True:
          count = direct algorithms + pre-computed descendant_algorithm_count.

        Additionally:
        - Adds a has_children flag from pre-computed has_navigable_children column.
        - Optionally filters for published output and visible organisation pages.

        Note: The pre-computed columns are updated via recalculate_hierarchy_stats()
        when algorithms are published/retracted.
        """
        count_expr = all_org_counts.c.count

        if include_children:
            # Use pre-computed descendant_algorithm_count instead of recursive CTE
            count_expr = all_org_counts.c.count + models.Organisation.descendant_algorithm_count

        stmt = (
            select(
                models.Organisation.code,
                count_expr.label("count"),
                organisation_details_lang.c.name,
                models.Organisation.show_page,
                models.Organisation.roo_type,
                models.Organisation.org_id,
                models.Organisation.part_of,
                models.Organisation.relation_with_ministry,
                # Use pre-computed has_navigable_children instead of correlated subquery
                models.Organisation.has_navigable_children.label("has_children"),
                # index 9: already stripped of "Ministerie van", matches RelationWithMinistry directly
                models.Organisation.official_name_without_type,
            )
            .select_from(all_org_counts)
            .join(
                models.Organisation,
                models.Organisation.org_id == all_org_counts.c.org_id,
            )
            .join(
                organisation_details_lang,
                organisation_details_lang.c.organisation_id == models.Organisation.id,
                isouter=True,
            )
        )
        if published:
            # Use the organisation's own count (not including children) for the published filter.
            # This ensures parent organisations without their own published algorithms
            # or organisation details page are not counted as published.
            stmt = stmt.where(
                or_(all_org_counts.c.count > 0, models.Organisation.show_page),
                and_(organisation_details_lang.c.name.isnot(None)),
            )
        else:
            stmt = stmt.order_by(desc(count_expr), organisation_details_lang.c.name)
        return stmt

    def get_overview_by_lang(self, lang: Language) -> list[schemas.OrganisationOverview]:
        published_nl_algos = self.gen_published_nl_algos()

        all_org_counts = self.gen_all_org_counts(published_nl_algos)

        organisation_details_lang = self.gen_organisation_details_lang(lang)

        conditional_org_counts = self.gen_conditional_org_counts(
            all_org_counts, organisation_details_lang
        )
        stmt = conditional_org_counts.order_by(organisation_details_lang.c.name)
        results = self.session.execute(stmt).all()

        return [schemas.OrganisationOverview.model_validate(o) for o in results]

    def get_overview_by_type_by_lang(
        self,
        type: OrgType | None,
        lang: Language,
        filter_clause: ColumnElement[bool] | None,
        include_children: bool = False,
    ) -> list[schemas.OrganisationOverview]:
        published_nl_algos = self.gen_published_nl_algos()

        all_org_counts = self.gen_all_org_counts(published_nl_algos)

        organisation_details_lang = self.gen_organisation_details_lang(lang, filter_clause)

        conditional_org_counts = self.gen_conditional_org_counts(
            all_org_counts,
            organisation_details_lang,
            published=True,
            include_children=include_children,
        )

        if type == OrgType.overig:
            nld_label = org_type_mapping[Language.NLD][OrgType.overig]
            conditional_org_counts = conditional_org_counts.where(
                or_(
                    models.Organisation.roo_type.is_(None),
                    func.string_to_array(models.Organisation.roo_type, ";").op("&&")(
                        array([nld_label])
                    ),
                )
            )
        elif type:
            nld_label = org_type_mapping[Language.NLD][type]
            conditional_org_counts = conditional_org_counts.where(
                func.string_to_array(models.Organisation.roo_type, ";").op("&&")(array([nld_label]))
            )
        stmt = conditional_org_counts.order_by(organisation_details_lang.c.name)
        results = self.session.execute(stmt).all()

        return [schemas.OrganisationOverview.model_validate(o) for o in results]

    def get_aggregated_organisations_by_filter_by_lang(
        self,
        filter: ColumnElement[bool],
        lang: Language,
        sort_opt: SortOption,
    ) -> tuple[list[schemas.FilterData], list[schemas.FilterData]]:
        subquery = (
            select(
                models.Algoritme.organisation_id,
                func.count(models.Algoritme.id).label("count"),
            )
            .join(models.Organisation)
            .join(
                models.AlgoritmeVersion,
                models.AlgoritmeVersion.algoritme_id == models.Algoritme.id,
            )
            .where(filter)
            .group_by(models.Algoritme.organisation_id)
            .subquery()
        )

        stmt = (
            select(
                models.Organisation.roo_type,
                models.OrganisationDetails.name,
                models.Organisation.code,
                models.Organisation.org_id,
                models.Organisation.has_navigable_children,
                models.Organisation.descendant_algorithm_count,
                subquery.c.count,
            )
            .select_from(models.Organisation)
            .join(
                subquery,
                models.Organisation.id == subquery.c.organisation_id,
            )
            .join(
                models.OrganisationDetails,
                and_(
                    models.Organisation.id == models.OrganisationDetails.organisation_id,
                    models.OrganisationDetails.language == lang,
                ),
            )
        )

        org_rows = [
            schemas.OrganisationGrouping.model_validate(o)
            for o in self.session.execute(stmt).mappings().all()
        ]
        types_present: set[OrgType] = set()
        for r in org_rows:
            for orgtype in get_orgtypes_from_roo_type(r.roo_type):
                types_present.add(orgtype)
        orgtype_counts: dict[OrgType, int] = dict.fromkeys(types_present, 0)
        org_results: list[schemas.FilterData] = []
        for org_row in org_rows:
            # Handles counting by organisation type. Compound roo_type values (e.g.
            # "Agentschap;Inspectie") count towards each type separately.
            for orgtype in get_orgtypes_from_roo_type(org_row.roo_type):
                orgtype_counts[orgtype] += org_row.count

            # Handles counting by organisations. key=org_id enables hierarchy expand/collapse.
            # count includes descendants so parent orgs show the full hierarchical total.
            org = FilterData(
                label=org_row.name,
                key=org_row.org_id,
                count=org_row.count + org_row.descendant_algorithm_count,
                has_children=org_row.has_navigable_children,
            )
            org_results.append(org)

        orgtype_results = [
            FilterData(label=org_type_mapping[lang][key], key=key, count=count)
            for key, count in orgtype_counts.items()
        ]
        orgtype_results.sort(key=lambda x: x.count, reverse=True)
        if sort_opt == SortOption.sort_name:
            org_results.sort(key=lambda x: x.label)
        if sort_opt == SortOption.sort_number:
            org_results.sort(key=lambda x: x.count, reverse=True)

        return org_results, orgtype_results

    def get_publishing_org_ids(self, lang: Language) -> set[str]:
        """org_ids counted as "publicerende organisaties" on the public organisation
        overview.

        Mirrors :func:`controllers.organisation.public.get_orgs_count` exactly (same
        underlying ``get_overview_by_type_by_lang`` call), so any consumer that wants
        to agree with the organisation-page total can reuse this set. Membership means:
        the organisation has at least one own published NLD algorithm *or* a visible
        organisation page (``show_page``), and has a name in ``lang``.
        """
        overview = self.get_overview_by_type_by_lang(
            type=None, lang=lang, filter_clause=None, include_children=True
        )
        return {o.org_id for o in overview}

    def get_descendant_org_ids(self, org_id: str) -> list[str]:
        """Return org_id and all descendant org_ids at every depth via parent_id chain."""
        base = select(models.Organisation.org_id).where(models.Organisation.org_id == org_id)
        cte = base.cte(name="descendants", recursive=True)
        recursive = select(models.Organisation.org_id).join(
            cte, models.Organisation.parent_id == cte.c.org_id
        )
        cte = cte.union_all(recursive)
        rows = self.session.execute(select(cte.c.org_id)).all()
        return [row[0] for row in rows]

    def get_name_by_org_id(self, org_id: str, lang: Language) -> str | None:
        """Return the display name for an org_id in the given language."""
        stmt = (
            select(models.OrganisationDetails.name)
            .join(
                models.Organisation,
                models.OrganisationDetails.organisation_id == models.Organisation.id,
            )
            .where(
                models.Organisation.org_id == org_id,
                models.OrganisationDetails.language == lang,
            )
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def get_ministry_name_by_relation(self, relation: str, lang: Language) -> str | None:
        """Return the translated display name of the ministry whose official_name_without_type equals relation."""
        stmt = (
            select(models.OrganisationDetails.name)
            .join(
                models.Organisation,
                models.OrganisationDetails.organisation_id == models.Organisation.id,
            )
            .where(
                models.Organisation.official_name_without_type == relation,
                models.OrganisationDetails.language == lang,
                func.string_to_array(models.Organisation.roo_type, ";").op("&&")(
                    array([org_type_mapping[Language.NLD][OrgType.ministerie]])
                ),
            )
            .limit(1)
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def get_ministry_display_names(self, lang: Language) -> dict[str, str]:
        """Map each ministry's Dutch ``official_name_without_type`` to its ``lang`` display
        name (``OrganisationDetails.name``), for the dashboard tables.

        Batched equivalent of :meth:`get_ministry_name_by_relation`: the dashboard rows are
        keyed on ``RelationWithMinistry`` values, which equal ``official_name_without_type``
        for ministry orgs, so this map is looked up by the row name. Callers fall back to the
        Dutch name for any ministry without a translation.
        """
        stmt = (
            select(
                models.Organisation.official_name_without_type,
                models.OrganisationDetails.name,
            )
            .join(
                models.Organisation,
                models.OrganisationDetails.organisation_id == models.Organisation.id,
            )
            .where(
                models.OrganisationDetails.language == lang,
                func.string_to_array(models.Organisation.roo_type, ";").op("&&")(
                    array([self._nld(OrgType.ministerie)])
                ),
            )
        )
        display_names: dict[str, str] = {}
        for dutch_name, localized_name in self.session.execute(stmt).all():
            if dutch_name and localized_name and dutch_name not in display_names:
                display_names[dutch_name] = localized_name
        return display_names

    def add(self, item: schemas.OrganisationIn) -> schemas.OrganisationDB:
        organization = models.Organisation(**item.model_dump())
        self.session.add(organization)
        self.session.flush()

        return schemas.OrganisationDB.model_validate(organization)

    def get_by_code(self, code: str) -> schemas.OrganisationDB | None:
        stmt = select(models.Organisation).where(models.Organisation.code == code)
        organisation = self.session.execute(stmt).scalars().first()
        if organisation:
            return schemas.OrganisationDB.model_validate(organisation)

    def find_publishing_by_name(
        self, mention: str, min_score: float
    ) -> list[OrganisationNameMatch]:
        """Organisaties met minstens één gepubliceerd algoritme waarvan een naam op
        ``mention`` lijkt, beste eerst. ``mention`` in kleine letters."""
        rows = self.session.execute(
            _PUBLISHING_BY_NAME,
            {"mention": mention, "min_score": min_score, "published": State.PUBLISHED.value},
        ).all()
        return [
            OrganisationNameMatch(
                code=r.code, org_id=r.org_id, name=r.display, score=float(r.score)
            )
            for r in rows
        ]

    def published_counts_per_organisation(
        self, org_type: OrgType | None
    ) -> list[tuple[str, str, int]]:
        """Gepubliceerde algoritmebeschrijvingen per organisatie, meeste eerst. Telt
        rechtstreeks op de huidige versies: organisation_details en action_history,
        waar de dashboardqueries op leunen, zijn niet in elke omgeving gevuld."""
        name = func.coalesce(
            Organisation.official_name,
            Organisation.preferred_name_including_type,
            Organisation.code,
        ).label("name")
        stmt = (
            select(name, Organisation.org_id, func.count().label("n"))
            .select_from(models.AlgoritmeVersion)
            .join(models.Algoritme, models.Algoritme.id == models.AlgoritmeVersion.algoritme_id)
            .join(Organisation, Organisation.id == models.Algoritme.organisation_id)
            .where(
                models.AlgoritmeVersion.state == State.PUBLISHED,
                models.AlgoritmeVersion.language == Language.NLD,
            )
            .group_by(name, Organisation.org_id)
            .order_by(desc("n"), name)
        )
        if org_type is not None:
            label = org_type_mapping[Language.NLD][org_type]
            stmt = stmt.where(
                func.string_to_array(Organisation.roo_type, ";").op("&&")(array([label]))
            )
        return [(row.name, row.org_id, row.n) for row in self.session.execute(stmt)]

    def get_by_org_id(self, org_id: str) -> schemas.OrganisationDB | None:
        stmt = select(models.Organisation).where(models.Organisation.org_id == org_id)
        organisation = self.session.execute(stmt).scalars().first()
        if organisation:
            return schemas.OrganisationDB.model_validate(organisation)

    def get_roo_known_org_ids(self) -> set[str]:
        """org_ids of organisations sourced from ROO (last_updated_dt_tooi set).

        ROO is the golden standard: only these count as "known in ROO". Used by the
        grouped dashboard maps to keep ROO organisations interactive and grey out
        the rest. The signal is the ROO/TOOI sync timestamp rather than
        the org_id format, because some ROO orgs use non-"so" 6-digit org_ids.
        """
        stmt = select(models.Organisation.org_id).where(
            models.Organisation.org_id.is_not(None),
            models.Organisation.last_updated_dt_tooi.is_not(None),
        )
        return {row[0] for row in self.session.execute(stmt).all()}

    def get_by_lars(self, lars: str) -> schemas.OrganisationDB | None:
        stmt = (
            select(models.Organisation).join(models.Algoritme).where(models.Algoritme.lars == lars)
        )
        organisation = self.session.execute(stmt).scalars().first()
        if organisation:
            return schemas.OrganisationDB.model_validate(organisation)

    def get_by_id(self, org_id: int) -> schemas.OrganisationDB | None:
        stmt = select(models.Organisation).where(models.Organisation.id == org_id)
        organisation = self.session.execute(stmt).scalars().first()
        if organisation:
            return schemas.OrganisationDB.model_validate(organisation)

    def get_by_type(self, type: OrgType) -> list[schemas.OrganisationDB]:
        if type == OrgType.overig:
            nld_label = org_type_mapping[Language.NLD][OrgType.overig]
            stmt = select(models.Organisation).where(
                or_(
                    models.Organisation.roo_type.is_(None),
                    func.string_to_array(models.Organisation.roo_type, ";").op("&&")(
                        array([nld_label])
                    ),
                )
            )
        else:
            nld_label = org_type_mapping[Language.NLD][type]
            stmt = select(models.Organisation).where(
                func.string_to_array(models.Organisation.roo_type, ";").op("&&")(array([nld_label]))
            )
        orgs = self.session.execute(stmt).scalars().all()
        return [schemas.OrganisationDB.model_validate(o) for o in orgs]

    def get_zbo_with_counts(self) -> list[schemas.ZboOrganisationCount]:
        nld_label = org_type_mapping[Language.NLD][OrgType.zelfstandig_bestuursorgaan]
        published_nl_algos = self.gen_published_nl_algos()
        all_org_counts = self.gen_all_org_counts(published_nl_algos)
        organisation_details_lang = self.gen_organisation_details_lang(Language.NLD)

        stmt = (
            select(
                organisation_details_lang.c.name,
                models.Organisation.org_id,
                all_org_counts.c.count,
            )
            .select_from(all_org_counts)
            .join(
                models.Organisation,
                models.Organisation.org_id == all_org_counts.c.org_id,
            )
            .join(
                organisation_details_lang,
                organisation_details_lang.c.organisation_id == models.Organisation.id,
                isouter=True,
            )
            .where(
                all_org_counts.c.count > 0,
                func.string_to_array(models.Organisation.roo_type, ";").op("&&")(
                    array([nld_label])
                ),
            )
            .order_by(desc(all_org_counts.c.count))
        )
        return [
            ZboOrganisationCount(name=name, org_id=org_id, count=count)
            for name, org_id, count in self.session.execute(stmt).all()
        ]

    def update_by_code(self, code: str, item: schemas.OrganisationIn) -> None:
        stmt = (
            update(models.Organisation).where(models.Organisation.code == code).values(**dict(item))
        )
        self.session.execute(stmt)
        self.session.commit()

    def update_by_org_id(self, org_id: str, item: schemas.OrganisationIn) -> None:
        stmt = (
            update(models.Organisation)
            .where(models.Organisation.org_id == org_id)
            .values(**dict(item))
        )
        self.session.execute(stmt)
        self.session.commit()

    def get_top_20(self, language: Language) -> list[OrganisationTop20]:
        stmt = (
            select(func.count(models.Organisation.id), models.OrganisationDetails.name)
            .select_from(models.Organisation)
            .join(models.Algoritme)
            .join(
                models.AlgoritmeVersion,
                and_(
                    models.AlgoritmeVersion.algoritme_id == models.Algoritme.id,
                    models.AlgoritmeVersion.language == language,
                    models.AlgoritmeVersion.state == State.PUBLISHED,
                ),
            )
            .join(
                models.OrganisationDetails,
                and_(
                    models.Organisation.id == models.OrganisationDetails.organisation_id,
                    models.OrganisationDetails.language == language,
                ),
            )
            .group_by(models.OrganisationDetails.name)
            .order_by(desc(func.count(models.Organisation.id)))
            .limit(20)
        )
        org_counts = self.session.execute(stmt).all()
        return [OrganisationTop20(name=o[1], count=o[0]) for o in org_counts]

    def get_org_code_to_org_id_mapping(self) -> dict[str, str]:
        """
        Returns a mapping of org_code to org_id.
        """
        stmt = select(models.Organisation.code, models.Organisation.org_id)
        result = self.session.execute(stmt).all()
        return {org.code: org.org_id for org in result}

    def _nld(self, orgtype: OrgType) -> str:
        return org_type_mapping[Language.NLD][orgtype]

    def _roo_matches_any(self, conditional_org_counts, labels: list[str]):
        """SQL filter: string_to_array(roo_type, ';') && ARRAY[labels]
        True if any element in the roo_type semicolon list exists in labels.
        Works for both single values ("Politie") and compound values ("Agentschap;Inspectie").
        """
        roo_type_col = conditional_org_counts.c.roo_type
        return func.string_to_array(roo_type_col, ";").op("&&")(array(labels))

    def get_ministeries_KD(self, conditional_org_counts) -> Select:
        return select(conditional_org_counts).where(
            self._roo_matches_any(conditional_org_counts, [self._nld(OrgType.ministerie)])
        )

    def get_agentschappen(self, conditional_org_counts) -> Select:
        return select(conditional_org_counts).where(
            self._roo_matches_any(conditional_org_counts, [self._nld(OrgType.agentschap)])
        )

    def get_UTO(self, conditional_org_counts) -> Select:
        return select(conditional_org_counts).where(
            self._roo_matches_any(
                conditional_org_counts,
                [
                    self._nld(OrgType.agentschap),
                    self._nld(OrgType.politie),
                    self._nld(OrgType.inspectie),
                    self._nld(OrgType.zelfstandig_bestuursorgaan),
                    self._nld(OrgType.rechtspraak),
                    self._nld(OrgType.openbaar_lichaam_voor_beroep_en_bedrijf),
                ],
            )
        )

    def get_BOO(self, conditional_org_counts) -> Select:
        return select(conditional_org_counts).where(
            self._roo_matches_any(
                conditional_org_counts,
                [
                    self._nld(OrgType.adviescollege),
                    self._nld(OrgType.interdepartementale_commissie),
                    self._nld(OrgType.koepelorganisatie),
                    self._nld(OrgType.regionaal_samenwerkingsorgaan),
                ],
            )
        )

    def get_Overig(self, conditional_org_counts) -> Select:
        return select(conditional_org_counts).where(
            self._roo_matches_any(
                conditional_org_counts,
                [
                    self._nld(OrgType.organisatie_met_overheidsbemoeienis),
                    self._nld(OrgType.organisatieonderdeel),
                ],
            )
        )

    def get_OverigPublic(self, conditional_org_counts) -> Select:
        return select(conditional_org_counts).where(
            self._roo_matches_any(
                conditional_org_counts,
                [
                    self._nld(OrgType.organisatieonderdeel),
                    self._nld(OrgType.politie),
                ],
            )
        )

    def get_overview_published_nat_org(
        self, language: Language
    ) -> list[NationalOrganisationsCount]:
        published_nl_algos = self.gen_published_nl_algos()
        all_org_counts = self.gen_all_org_counts(published_nl_algos)
        organisation_details_lang = self.gen_organisation_details_lang(language)
        conditional_org_counts = self.gen_conditional_org_counts(
            all_org_counts, organisation_details_lang, published=True
        ).subquery()

        ministeries = self.get_ministeries_KD(conditional_org_counts)
        uto_stmt = self.get_UTO(conditional_org_counts)
        boo_stmt = self.get_BOO(conditional_org_counts)
        overige = self.get_Overig(conditional_org_counts)

        results_ministeries = self.session.execute(ministeries).all()
        results_uto = self.session.execute(uto_stmt).all()
        results_boo = self.session.execute(boo_stmt).all()
        results_overig = self.session.execute(overige).all()
        overview_nat_orgs: list[dict[str, int | str]] = []
        for ministry in RelationWithMinistry:
            overview_nat_org: dict[str, int | str] = {
                OrganisationCluster.Name: ministry.value,
                OrganisationCluster.Total: 0,
                OrganisationCluster.KD: 0,
                OrganisationCluster.UTO: 0,
                OrganisationCluster.BOO: 0,
                OrganisationCluster.Overig: 0,
            }
            overview_nat_orgs.append(overview_nat_org)

        self.update_overview(
            overview_nat_orgs, results_ministeries, OrganisationCluster.KD, kd=True
        )
        self.update_overview(overview_nat_orgs, results_uto, OrganisationCluster.UTO)
        self.update_overview(overview_nat_orgs, results_boo, OrganisationCluster.BOO)
        self.update_overview(overview_nat_orgs, results_overig, OrganisationCluster.Overig)
        return [NationalOrganisationsCount.model_validate(d) for d in overview_nat_orgs]

    @staticmethod
    def _matching_cluster_key(row, dict_nat_org, kd: bool) -> str | None:
        """Which of `row`'s two candidate ministry identifiers (if either) names a
        cluster present in `dict_nat_org`, or `None` if neither does.

        KD rows are ministry orgs: `official_name_without_type` already matches
        `RelationWithMinistry` values directly (e.g. "Economische Zaken"). Non-KD
        rows carry `relation_with_ministry` set by the ROO import.
        """
        ministry_key = row.official_name_without_type if kd else row.relation_with_ministry
        if ministry_key is not None and ministry_key in dict_nat_org[OrganisationCluster.Name]:
            return ministry_key
        if row.part_of is not None and row.part_of in dict_nat_org[OrganisationCluster.Name]:
            return row.part_of
        return None

    def update_overview(self, overview_nat_orgs, results, org_cluster, kd: bool = False):
        for dict_nat_org in overview_nat_orgs:
            for row in results:
                key = self._matching_cluster_key(row, dict_nat_org, kd)
                if key is None:
                    continue
                dict_nat_org[org_cluster] += row.count
                dict_nat_org[OrganisationCluster.Total] += row.count

    def get_overview_published_nat_org_public(
        self, language: Language
    ) -> list[NationalOrganisationsCountDashboard]:
        published_nl_algos = self.gen_published_nl_algos()
        all_org_counts = self.gen_all_org_counts(published_nl_algos)
        organisation_details_lang = self.gen_organisation_details_lang(language)
        conditional_org_counts = self.gen_conditional_org_counts(
            all_org_counts, organisation_details_lang, published=True
        ).subquery()

        ministeries = self.get_ministeries_KD(conditional_org_counts)
        agentschappen = self.get_agentschappen(conditional_org_counts)
        overige = self.get_OverigPublic(conditional_org_counts)

        results_ministeries = self.session.execute(ministeries).all()
        results_agentschappen = self.session.execute(agentschappen).all()
        results_overig = self.session.execute(overige).all()
        overview_nat_orgs: list[dict[str, int | str | None]] = []
        for ministry in RelationWithMinistry:
            overview_nat_org: dict[str, str | int | None] = {
                OrganisationCluster.Name: ministry.value,
                OrganisationCluster.Total: 0,
                OrganisationCluster.KD: 0,
                OrganisationCluster.Agency: 0,
                OrganisationCluster.Overig: 0,
            }
            overview_nat_orgs.append(overview_nat_org)

        self.update_overview(
            overview_nat_orgs, results_ministeries, OrganisationCluster.KD, kd=True
        )
        self.update_overview(overview_nat_orgs, results_agentschappen, OrganisationCluster.Agency)
        self.update_overview(overview_nat_orgs, results_overig, OrganisationCluster.Overig)

        # Fetch all Ministry-type orgs to build a name → org_id map.
        # official_name_without_type already matches RelationWithMinistry values directly,
        # so no OrganisationDetails join or "Ministerie van" stripping is needed.
        all_ministeries_stmt = select(
            models.Organisation.org_id,
            models.Organisation.official_name_without_type,
        ).where(
            func.string_to_array(models.Organisation.roo_type, ";").op("&&")(
                array([self._nld(OrgType.ministerie)])
            )
        )
        all_ministeries = self.session.execute(all_ministeries_stmt).all()

        ministry_org_id_map: dict[str, str] = {}
        for org_id, name in all_ministeries:
            if name and name not in ministry_org_id_map:
                ministry_org_id_map[name] = org_id

        # Localized ministry display name per row (NLD keeps the Dutch name unchanged); the
        # Dutch ``name`` stays the ?ministry= filter value.
        display_names = (
            {} if language == Language.NLD else self.get_ministry_display_names(language)
        )

        for overview in overview_nat_orgs:
            ministry_name = str(overview[OrganisationCluster.Name])
            matched_key = next(
                (k for k in ministry_org_id_map if k in ministry_name or ministry_name in k),
                None,
            )
            overview[OrganisationCluster.OrgId] = (
                ministry_org_id_map.get(matched_key) if matched_key is not None else None
            )
            overview[OrganisationCluster.DisplayName] = display_names.get(
                ministry_name, ministry_name
            )

        return [NationalOrganisationsCountDashboard.model_validate(d) for d in overview_nat_orgs]

    def get_overview_published_by_pubcat_per_ministry(
        self, language: Language
    ) -> list[PublicationCategoryPerMinistryDashboard]:
        """One row per ministry with the number of published algorithm descriptions rolling
        up to that ministry, broken down by publication category (high-risk AI systems,
        impactful, other) + a Total.

        Every cell is computed with the *same* predicate the overview ``?ministry=`` /
        ``?publicationcategory=`` filter uses (``controllers/smart_search.py`` ->
        ``get_count_by_filter``), so clicking a number lands on exactly those algorithms:
        national orgs only (roo_type in ministerie/agentschap/organisatieonderdeel/politie),
        matched to a ministry via ``relation_with_ministry`` / ``official_name_without_type``
        / ``part_of`` (exact ``==``, OR-ed), counted per language.
        """
        national_org_type_labels = [
            self._nld(OrgType.ministerie),
            self._nld(OrgType.agentschap),
            self._nld(OrgType.organisatieonderdeel),
            self._nld(OrgType.politie),
        ]

        stmt = (
            select(
                models.Organisation.relation_with_ministry,
                models.Organisation.official_name_without_type,
                models.Organisation.part_of,
                models.AlgoritmeVersion.publication_category,
                func.count(models.AlgoritmeVersion.id).label("count"),
            )
            .select_from(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .join(models.Organisation)
            .where(
                models.AlgoritmeVersion.state == State.PUBLISHED,
                models.AlgoritmeVersion.language == language,
                func.string_to_array(models.Organisation.roo_type, ";").op("&&")(
                    array(national_org_type_labels)
                ),
            )
            .group_by(
                models.Organisation.relation_with_ministry,
                models.Organisation.official_name_without_type,
                models.Organisation.part_of,
                models.AlgoritmeVersion.publication_category,
            )
        )
        rows = self.session.execute(stmt).all()

        # Canonical (Dutch) A/B/C order + the stored strings, used both to bucket each row
        # and to build the ?publicationcategory= link value.
        canonical_order = _permitted_values("publication_category")
        stored_by_canonical = _stored_values_by_canonical(canonical_order)
        column_values = [stored_by_canonical[c] for c in canonical_order]
        value_to_index = {value: idx for idx, value in enumerate(column_values)}

        overview: dict[str, dict] = {
            ministry.value: {"total": 0, "categories": [0] * len(column_values)}
            for ministry in RelationWithMinistry
        }

        for row in rows:
            # Reproduce the overview's OR predicate: the org belongs to every ministry M that
            # exactly equals one of its three fields. Count the row once per matched ministry.
            matched = {
                field
                for field in (
                    row.relation_with_ministry,
                    row.official_name_without_type,
                    row.part_of,
                )
                if field in overview
            }
            idx = value_to_index.get(row.publication_category)
            for ministry_name in matched:
                bucket = overview[ministry_name]
                bucket["total"] += row.count
                if idx is not None:
                    bucket["categories"][idx] += row.count

        # name -> org_id for ministry orgs (official_name_without_type already matches
        # RelationWithMinistry values directly), reused from get_overview_published_nat_org_public.
        all_ministeries_stmt = select(
            models.Organisation.org_id,
            models.Organisation.official_name_without_type,
        ).where(
            func.string_to_array(models.Organisation.roo_type, ";").op("&&")(
                array([self._nld(OrgType.ministerie)])
            )
        )
        ministry_org_id_map: dict[str, str] = {}
        for org_id, name in self.session.execute(all_ministeries_stmt).all():
            if name and name not in ministry_org_id_map:
                ministry_org_id_map[name] = org_id

        # Localized ministry display name per row (NLD keeps the Dutch name unchanged); the
        # Dutch ``name`` stays the ?ministry= filter value.
        display_names = (
            {} if language == Language.NLD else self.get_ministry_display_names(language)
        )

        results: list[PublicationCategoryPerMinistryDashboard] = []
        for name, bucket in overview.items():
            matched_key = next(
                (k for k in ministry_org_id_map if k in name or name in k),
                None,
            )
            results.append(
                PublicationCategoryPerMinistryDashboard(
                    name=name,
                    display_name=display_names.get(name, name),
                    org_id=ministry_org_id_map.get(matched_key) if matched_key else None,
                    total=bucket["total"],
                    high_risk=bucket["categories"][0],
                    impactful=bucket["categories"][1],
                    other=bucket["categories"][2],
                    high_risk_value=column_values[0],
                    impactful_value=column_values[1],
                    other_value=column_values[2],
                )
            )
        return results

    def get_org_relation_based_on_org_id(self, org_id: str) -> schemas.OrganisationRelationResponse:
        """
        Recursively get the hierarchy for the given organisation org_id.
        """

        def get_org_relation(org_id: str):
            stmt = (
                select(
                    models.Organisation.org_id,
                    models.Organisation.parent_id,
                    models.Organisation.child_id,
                    models.Organisation.official_name,
                )
                .select_from(models.Organisation)
                .where(models.Organisation.org_id == org_id)
            )
            results = self.session.execute(stmt).first()
            return results

        hierarchy = []
        org_ids_in_path = []
        current_org = get_org_relation(org_id)

        if not current_org:
            return OrganisationRelationResponse(org_id=org_id, hierarchy=[], hierarchy_path="")

        visited: set[str] = set()
        while current_org:
            current_org_id, parent_id, _child_id, name = current_org
            visited.add(current_org_id)
            hierarchy.append(
                {
                    "org_id": current_org_id,
                    "name": name,
                }
            )
            if current_org_id != org_id:
                org_ids_in_path.append(current_org_id)
            if parent_id and parent_id not in visited:
                current_org = get_org_relation(parent_id)
            else:
                break

        hierarchy.reverse()
        org_ids_in_path.reverse()
        hierarchy_path = "/".join(org_ids_in_path)

        return OrganisationRelationResponse(
            org_id=org_id,
            hierarchy_path=hierarchy_path,
            hierarchy=[OrganisationRelationHierarchy(**entry) for entry in hierarchy],
        )

    def get_hierarchy_paths(self, org_ids: list[str]) -> dict[str, str]:
        """Resolve the hierarchy path for many organisations in ONE query.

        Use this, not `get_org_relation_based_on_org_id` above, whenever more
        than one organisation is involved: that one walks the tree with a SELECT
        per level, so a page of results would become dozens of sequential
        queries.

        Returns {org_id: "grandparent/parent"}; no parent maps to "".
        """
        if not org_ids:
            return {}

        anchors = select(
            Organisation.org_id.label("root"),
            Organisation.parent_id.label("parent_id"),
            literal(0).label("depth"),
        ).where(Organisation.org_id.in_(set(org_ids)))
        ancestors = anchors.cte("ancestors", recursive=True)
        ancestors = ancestors.union_all(
            select(
                ancestors.c.root,
                Organisation.parent_id,
                ancestors.c.depth + 1,
            )
            .join(ancestors, Organisation.org_id == ancestors.c.parent_id)
            # Cycle guard: parent_id has no foreign key, so a bad load could
            # introduce a loop and this CTE would never terminate, hanging every
            # search that touches the row and pinning its connection. UNION does
            # not help -- the depth column makes every row distinct, so dedup
            # never fires. Real maximum depth is 4.
            .where(ancestors.c.depth < 20)
        )
        rows = self.session.execute(
            select(ancestors.c.root, ancestors.c.parent_id, ancestors.c.depth)
            .where(ancestors.c.parent_id.is_not(None))
            .order_by(ancestors.c.root, ancestors.c.depth.desc())
        ).all()

        paths: dict[str, list[str]] = {}
        for root, parent_id, _depth in rows:
            paths.setdefault(root, []).append(parent_id)
        return {org_id: "/".join(paths.get(org_id, [])) for org_id in set(org_ids)}

    def get_org_child_relation_based_on_org_id(
        self, org_id: str, lang: Language
    ) -> schemas.OrganisationChildRelationResponse:
        """
        Get child organisations for navigation, using pre-computed hierarchy stats
        for fast performance.
        """

        def get_org_relation(org_id: str, lang: Language):
            """Retrieve org_id, amount of published algorithms for org_id and its name."""
            count_stmt = (
                select(func.count(models.AlgoritmeVersion.id))
                .select_from(models.AlgoritmeVersion)
                .join(
                    models.Algoritme,
                    models.AlgoritmeVersion.algoritme_id == models.Algoritme.id,
                )
                .join(
                    models.Organisation,
                    models.Algoritme.organisation_id == models.Organisation.id,
                )
                .where(
                    models.Organisation.org_id == org_id,
                    models.AlgoritmeVersion.state == State.PUBLISHED,
                    models.AlgoritmeVersion.language == lang,
                )
            ).scalar_subquery()

            stmt = (
                select(
                    models.Organisation.org_id,
                    models.OrganisationDetails.name,
                    count_stmt.label("count"),
                )
                .join(models.OrganisationDetails)
                .where(
                    models.Organisation.org_id == org_id,
                    models.OrganisationDetails.language == lang,
                )
            )
            return self.session.execute(stmt).first()

        def get_org_children(org_id: str, lang: Language):
            """Retrieve child organisations using pre-computed hierarchy columns."""
            stmt = (
                select(
                    models.Organisation.org_id,
                    models.OrganisationDetails.name,
                    # Use pre-computed column for has_children flag
                    # This correctly accounts for children that have descendants with
                    # published algorithms, not just direct children with algorithms
                    models.Organisation.has_navigable_children,
                    models.Organisation.show_page,
                    models.Organisation.has_published_descendants,
                )
                .join(models.OrganisationDetails)
                .where(
                    models.Organisation.parent_id == org_id,
                    models.OrganisationDetails.language == lang,
                )
            )
            return self.session.execute(stmt).all()

        def get_children_published_counts(parent_org_id: str, lang: Language) -> dict:
            """Retrieve count of child organisation published algorithms."""
            stmt = (
                select(
                    models.Organisation.org_id,
                    func.count(models.AlgoritmeVersion.id).label("count"),
                )
                .select_from(models.Organisation)
                .join(
                    models.Algoritme,
                    models.Algoritme.organisation_id == models.Organisation.id,
                )
                .join(
                    models.AlgoritmeVersion,
                    models.AlgoritmeVersion.algoritme_id == models.Algoritme.id,
                )
                .where(
                    models.Organisation.parent_id == parent_org_id,
                    models.AlgoritmeVersion.state == State.PUBLISHED,
                    models.AlgoritmeVersion.language == lang,
                )
                .group_by(models.Organisation.org_id)
            )
            rows = self.session.execute(stmt).all()
            return {row.org_id: row.count for row in rows}

        current_org = get_org_relation(org_id, lang)
        if not current_org:
            return OrganisationChildRelationResponse(
                org_id=org_id, name=None, children=[], count=None, has_children=None
            )
        org_id, name, parent_count = current_org

        children_rows = get_org_children(org_id, lang)
        child_counts = get_children_published_counts(org_id, lang)

        children = []
        for row in children_rows:
            (
                c_org_id,
                c_name,
                has_navigable_children,
                show_page,
                has_published_descendants,
            ) = row
            child_count = child_counts.get(c_org_id, 0)

            # Include child in navigation if:
            # 1. It has its own published algorithms, OR
            # 2. It has show_page = True (organisation details page), OR
            # 3. It has descendants with published algorithms (pre-computed)
            if child_count > 0 or show_page or has_published_descendants:
                children.append(
                    OrganisationRelationHierarchy(
                        org_id=c_org_id,
                        name=c_name,
                        count=child_count,
                        has_children=has_navigable_children,
                    )
                )
        children.sort(key=lambda c: c.name or "")
        return OrganisationChildRelationResponse(
            org_id=org_id, name=name, count=parent_count, children=children
        )

    @staticmethod
    def _propagate_descendant_counts(
        org_map: dict[str, tuple[str | None, int]],
    ) -> dict[str, int]:
        """For every org with its own published-algorithm count, add that count to
        every ancestor's running total by walking up the parent chain.
        """
        descendant_counts: dict[str, int] = {}
        for parent_id, own_count in org_map.values():
            if own_count <= 0:
                continue
            visited: set[str] = set()
            while parent_id and parent_id not in visited:
                visited.add(parent_id)
                descendant_counts[parent_id] = descendant_counts.get(parent_id, 0) + own_count
                parent_data = org_map.get(parent_id)
                parent_id = parent_data[0] if parent_data else None
        return descendant_counts

    @staticmethod
    def _navigable_org_ids(org_details, orgs_with_published_set: set[str]) -> set[str]:
        """Orgs that should appear in navigation: those with their own published
        algorithms, an explicit show_page, or a published descendant.
        """
        return {
            row.org_id
            for row in org_details
            if row.org_id in orgs_with_published_set
            or row.show_page
            or row.has_published_descendants
        }

    @staticmethod
    def _parent_ids_with_navigable_children(org_details, navigable_orgs: set[str]) -> set[str]:
        return {
            row.parent_id for row in org_details if row.org_id in navigable_orgs and row.parent_id
        }

    def recalculate_hierarchy_stats(self) -> None:
        """
        Recalculates the pre-computed hierarchy stats for all organisations:
        - has_published_descendants: True if any descendant has published algorithms
        - descendant_algorithm_count: Sum of published algorithm counts for all descendants

        This should be called after algorithms are published or retracted.
        Uses recursive CTEs to compute the values efficiently in a single batch operation.
        """
        # Step 1: Reset all values to defaults
        self.session.execute(
            update(models.Organisation).values(
                has_published_descendants=False,
                descendant_algorithm_count=0,
                has_navigable_children=False,
            )
        )

        # Step 2: Get orgs with direct published algorithms and their counts
        orgs_with_counts = (
            select(
                models.Organisation.org_id,
                func.count(models.AlgoritmeVersion.id).label("count"),
            )
            .select_from(models.Organisation)
            .join(
                models.Algoritme,
                models.Algoritme.organisation_id == models.Organisation.id,
            )
            .join(
                models.AlgoritmeVersion,
                models.AlgoritmeVersion.algoritme_id == models.Algoritme.id,
            )
            .where(
                models.AlgoritmeVersion.state == State.PUBLISHED,
                models.AlgoritmeVersion.language == Language.NLD,
            )
            .group_by(models.Organisation.org_id)
        ).cte("orgs_with_counts")

        # Step 3: Recursive CTE to propagate published status UP to all ancestors
        # Base case: orgs with published algorithms
        published_ancestors_base = (
            select(
                models.Organisation.org_id.label("ancestor_org_id"),
                models.Organisation.org_id.label("source_org_id"),
            )
            .select_from(models.Organisation)
            .where(models.Organisation.org_id.in_(select(orgs_with_counts.c.org_id)))
        ).cte("published_ancestors", recursive=True)

        # Recursive case: add parents of orgs already in the set
        published_ancestors_recursive = (
            select(
                models.Organisation.org_id.label("ancestor_org_id"),
                published_ancestors_base.c.source_org_id,
            )
            .select_from(models.Organisation)
            .join(
                published_ancestors_base,
                models.Organisation.org_id
                == (
                    select(models.Organisation.parent_id)
                    .where(models.Organisation.org_id == published_ancestors_base.c.ancestor_org_id)
                    .correlate(published_ancestors_base)
                    .scalar_subquery()
                ),
            )
            .where(models.Organisation.org_id.isnot(None))
        )

        published_ancestors_cte = published_ancestors_base.union(published_ancestors_recursive)

        # Get distinct ancestor org_ids that have published descendants
        # (excluding themselves - only ancestors, not the source org itself)
        ancestors_with_published = (
            select(published_ancestors_cte.c.ancestor_org_id)
            .where(
                published_ancestors_cte.c.ancestor_org_id != published_ancestors_cte.c.source_org_id
            )
            .distinct()
        )

        # Step 4: Update has_published_descendants for ancestors
        self.session.execute(
            update(models.Organisation)
            .where(models.Organisation.org_id.in_(ancestors_with_published))
            .values(has_published_descendants=True)
        )

        # Step 5: Calculate descendant counts using a simpler approach
        # For each org with a parent, propagate its count up to all ancestors
        # We'll do this iteratively by level to avoid complex recursive aggregation

        # First, get all orgs with their parent and count
        org_data = self.session.execute(
            select(
                models.Organisation.org_id,
                models.Organisation.parent_id,
                func.coalesce(orgs_with_counts.c.count, 0).label("own_count"),
            )
            .select_from(models.Organisation)
            .outerjoin(
                orgs_with_counts,
                orgs_with_counts.c.org_id == models.Organisation.org_id,
            )
        ).all()

        # Build a map of org_id -> (parent_id, own_count)
        org_map = {row.org_id: (row.parent_id, row.own_count) for row in org_data}

        descendant_counts = self._propagate_descendant_counts(org_map)

        # Step 6: Update descendant_algorithm_count for each org
        if descendant_counts:
            case_stmt = case(descendant_counts, value=models.Organisation.org_id)
            self.session.execute(
                update(models.Organisation)
                .where(models.Organisation.org_id.in_(descendant_counts.keys()))
                .values(descendant_algorithm_count=case_stmt)
            )

        # Step 7: Calculate has_navigable_children
        # An org has navigable children if any direct child:
        # - Has own published algorithms (own_count > 0), OR
        # - Has has_published_descendants = True, OR
        # - Has show_page = True
        orgs_with_published_set = {org_id for org_id, (_, count) in org_map.items() if count > 0}

        # Get show_page and has_published_descendants for all orgs
        org_details = self.session.execute(
            select(
                models.Organisation.org_id,
                models.Organisation.parent_id,
                models.Organisation.show_page,
                models.Organisation.has_published_descendants,
            )
        ).all()

        navigable_orgs = self._navigable_org_ids(org_details, orgs_with_published_set)
        parents_with_navigable_children = self._parent_ids_with_navigable_children(
            org_details, navigable_orgs
        )

        # Update has_navigable_children
        if parents_with_navigable_children:
            self.session.execute(
                update(models.Organisation)
                .where(models.Organisation.org_id.in_(parents_with_navigable_children))
                .values(has_navigable_children=True)
            )

        self.session.commit()
