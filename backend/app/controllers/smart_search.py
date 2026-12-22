from sqlalchemy import ColumnElement, String, and_, cast, false, func, not_, or_, select, text
from sqlalchemy.dialects.postgresql import JSONB, array
from sqlalchemy.orm import Session

from app import crud as repositories
from app import models, schemas
from app.core.org_type_mapping import org_type_mapping
from app.middleware.authorisation.schemas import State
from app.schemas.misc import (
    Language,
    OrgType,
    standard_impact_assessment_titles_mapping,
)

SEARCH_STATEMENT_TIMEOUT_MS = 15_000


def _apply_search_statement_timeout(db: Session) -> None:
    """Bound every query in this request's transaction. ``is_local=true`` keeps it scoped
    to the current transaction, so it resets at request end and never affects migrations,
    exports or the hierarchy recompute."""
    db.execute(
        text("SELECT set_config('statement_timeout', :ms, true)").bindparams(
            ms=str(SEARCH_STATEMENT_TIMEOUT_MS)
        )
    )


def prep_search_for_query(search_query_value: str) -> str:
    adjusted_search_query = search_query_value.replace(" of ", " or ")
    return adjusted_search_query


def get_open_source_filter(open_source: bool) -> ColumnElement[bool]:
    has_source_code_link = and_(
        models.AlgoritmeVersion.publiccode.is_not(None),
        func.trim(models.AlgoritmeVersion.publiccode) != "",
    )
    return has_source_code_link if open_source else not_(has_source_code_link)


def get_basic_search_clause(searchtext: str, language: Language) -> ColumnElement[bool]:
    return models.AlgoritmeVersion.vector.op("@@")(
        func.websearch_to_tsquery(language.value, searchtext)
    )


def get_similarity_search_clause(
    db: Session, searchtext: str, language: Language
) -> ColumnElement[bool]:
    """
    Full text search query based on concatenation of a set of words from the 'words' table.
    The words are selected if their similarity is greater then the threshold when compared to the search value.
    """
    similarity_threshold = 0.4
    # similarity threshold is set to 0.4 because it returns good results

    # Resolved once: as a subquery the trigram scan ran again in every facet query.
    words = [
        word
        for word in db.scalars(
            select(models.Words.word).where(
                func.similarity(models.Words.word, searchtext) > similarity_threshold
            )
        )
        if word
    ]
    if not words:
        return false()
    return models.AlgoritmeVersion.vector.op("@@")(
        func.websearch_to_tsquery(language.value, " or ".join(words))
    )


_OptionalFilter = tuple[schemas.SelectedFilters | None, list[ColumnElement[bool]]] | None


def _status_filter(status: str | None) -> _OptionalFilter:
    if not status:
        return None
    return schemas.SelectedFilters(key="status", value=status), [
        models.AlgoritmeVersion.status == status
    ]


def _provider_filter(provider: str | None) -> _OptionalFilter:
    if not provider:
        return None
    return schemas.SelectedFilters(key="provider", value=provider), [
        models.AlgoritmeVersion.provider == provider
    ]


def _organisationtype_filter(
    organisationtype: OrgType | None, language: Language
) -> _OptionalFilter:
    if not organisationtype:
        return None
    selected = schemas.SelectedFilters(
        key="organisationtype",
        value=org_type_mapping[language][organisationtype],
    )
    if organisationtype == OrgType.overig:
        nld_label = org_type_mapping[Language.NLD][OrgType.overig]
        query_filter = or_(
            models.Organisation.roo_type.is_(None),
            func.string_to_array(models.Organisation.roo_type, ";").op("&&")(array([nld_label])),
        )
    elif organisationtype == OrgType.nationaal_overig:
        labels = [
            org_type_mapping[Language.NLD][OrgType.organisatieonderdeel],
            org_type_mapping[Language.NLD][OrgType.politie],
        ]
        query_filter = func.string_to_array(models.Organisation.roo_type, ";").op("&&")(
            array(labels)
        )
    else:
        nld_label = org_type_mapping[Language.NLD][organisationtype]
        query_filter = func.string_to_array(models.Organisation.roo_type, ";").op("&&")(
            array([nld_label])
        )
    return selected, [query_filter]


def _publicationcategory_filter(publicationcategory: str | None) -> _OptionalFilter:
    if not publicationcategory:
        return None
    return schemas.SelectedFilters(key="publicationcategory", value=publicationcategory), [
        models.AlgoritmeVersion.publication_category == publicationcategory
    ]


def _organisation_filter(
    organisation: str | None,
    include_children: bool,
    org_repo,
    language: Language,
) -> _OptionalFilter:
    if not organisation:
        return None
    org_name = org_repo.get_name_by_org_id(organisation, language) or organisation
    selected = schemas.SelectedFilters(key="organisation", value=org_name)
    if include_children:
        descendant_ids = org_repo.get_descendant_org_ids(organisation)
        query_filter = models.Organisation.org_id.in_(descendant_ids)
    else:
        query_filter = models.Organisation.org_id == organisation
    return selected, [query_filter]


def _ministry_filter(ministry: str | None, language: Language, org_repo) -> _OptionalFilter:
    if not ministry:
        return None
    # The displayed chip is localized for EN/FY (NLD keeps the raw Dutch value, matching
    # the dashboard rows); the query always keeps matching the raw Dutch value.
    ministry_display = (
        ministry
        if language == Language.NLD
        else (org_repo.get_ministry_name_by_relation(ministry, language) or ministry)
    )
    selected = schemas.SelectedFilters(key="ministry", value=ministry_display)
    query_filter = or_(
        models.Organisation.relation_with_ministry == ministry,
        models.Organisation.official_name_without_type == ministry,
        models.Organisation.part_of == ministry,
    )
    return selected, [query_filter]


def _ministry_national_orgtype_filter(
    ministry: str | None, organisationtype: OrgType | None
) -> _OptionalFilter:
    if not ministry or organisationtype:
        return None
    national_org_type_labels = [
        org_type_mapping[Language.NLD][OrgType.ministerie],
        org_type_mapping[Language.NLD][OrgType.agentschap],
        org_type_mapping[Language.NLD][OrgType.organisatieonderdeel],
        org_type_mapping[Language.NLD][OrgType.politie],
    ]
    query_filter = func.string_to_array(models.Organisation.roo_type, ";").op("&&")(
        array(national_org_type_labels)
    )
    return None, [query_filter]


def _relatie_ministerie_filter(
    relatie_ministerie: str | None, language: Language, org_repo
) -> _OptionalFilter:
    if not relatie_ministerie:
        return None
    ministry_name = (
        org_repo.get_ministry_name_by_relation(relatie_ministerie, language) or relatie_ministerie
    )
    selected = schemas.SelectedFilters(key="relatie_ministerie", value=ministry_name)
    return selected, [models.Organisation.relation_with_ministry == relatie_ministerie]


def _impact_assessment_filter(
    impact_assessment: schemas.ImpactAssessments | None, db: Session, language: Language
) -> _OptionalFilter:
    if not impact_assessment:
        return None
    impact_label = standard_impact_assessment_titles_mapping[language][impact_assessment]
    selected = schemas.SelectedFilters(key="impact_assessment", value=impact_label)
    return selected, get_impact_assessment_filters(impact_assessment, db, language)


def _escape_like(value: str) -> str:
    """Make ``%`` and ``_`` in user input literal inside a LIKE pattern."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _category_filter(category: str | None) -> _OptionalFilter:
    if not category:
        return None
    return schemas.SelectedFilters(key="category", value=category), [
        models.AlgoritmeVersion.category.ilike(f"%{_escape_like(category)}%", escape="\\")
    ]


def _open_source_filter(open_source: bool | None) -> _OptionalFilter:
    if open_source is None:
        return None
    return schemas.SelectedFilters(key="open_source", value=str(open_source).lower()), [
        get_open_source_filter(open_source)
    ]


def _searchtext_filter(
    searchtext: str, original_searchtext: str, language: Language
) -> _OptionalFilter:
    if not searchtext:
        return None
    selected = schemas.SelectedFilters(key="searchtext", value=original_searchtext)
    return selected, [get_basic_search_clause(searchtext, language)]


def _build_optional_filters(
    algoritme_query: schemas.algoritme_version.AlgoritmeQuery,
    searchtext: str,
    language: Language,
    db: Session,
    org_repo,
) -> list[_OptionalFilter]:
    """One entry per optional search filter; ``None`` where that filter doesn't apply."""
    return [
        _status_filter(algoritme_query.status),
        _provider_filter(algoritme_query.provider),
        _organisationtype_filter(algoritme_query.organisationtype, language),
        _publicationcategory_filter(algoritme_query.publicationcategory),
        _organisation_filter(
            algoritme_query.organisation, algoritme_query.include_children, org_repo, language
        ),
        _ministry_filter(algoritme_query.ministry, language, org_repo),
        _ministry_national_orgtype_filter(
            algoritme_query.ministry, algoritme_query.organisationtype
        ),
        _relatie_ministerie_filter(algoritme_query.relatie_ministerie, language, org_repo),
        _impact_assessment_filter(algoritme_query.impact_assessment, db, language),
        _category_filter(algoritme_query.category),
        _open_source_filter(algoritme_query.open_source),
        _searchtext_filter(searchtext, algoritme_query.searchtext, language),
    ]


def build_search_filters(
    algoritme_query: schemas.algoritme_version.AlgoritmeQuery,
    db: Session,
    language: Language,
    org_repo: repositories.OrganisationRepository,
) -> tuple[list[ColumnElement[bool]], list[schemas.SelectedFilters], str]:
    """The WHERE clauses of a search, the filters to show as selected, and the
    prepped search text. With a search text, its clause is the last entry.

    The caller owns ``org_repo``: a repository created here would commit in
    ``__del__`` on return and end the search's statement timeout.
    """
    searchtext = prep_search_for_query(algoritme_query.searchtext)
    selected_filters: list[schemas.SelectedFilters] = []
    query_filters: list[ColumnElement[bool]] = [
        models.AlgoritmeVersion.state == State.PUBLISHED,
        models.AlgoritmeVersion.language == language,
    ]
    for result in _build_optional_filters(algoritme_query, searchtext, language, db, org_repo):
        if result is None:
            continue
        selected, filters = result
        if selected is not None:
            selected_filters.append(selected)
        query_filters.extend(filters)
    return query_filters, selected_filters, searchtext


def search_algoritme_ids(
    algoritme_query: schemas.algoritme_version.AlgoritmeQuery,
    db: Session,
    language: Language,
) -> list[int]:
    """Every algorithm the search matches, on all pages: the same clause and
    similarity fallback as :func:`perform_smart_search`, for the download.

    Only these queries run under the search timeout; it is lifted again
    before returning, so the export that follows is not cut off.
    """
    _apply_search_statement_timeout(db)
    org_repo = repositories.OrganisationRepository(db)
    query_filters, _, searchtext = build_search_filters(algoritme_query, db, language, org_repo)
    repo = repositories.AlgoritmeVersionRepository(db)
    ids = repo.get_algoritme_ids_by_filter(and_(*query_filters))
    if not ids and searchtext:
        query_filters[-1] = get_similarity_search_clause(db, searchtext, language)
        ids = repo.get_algoritme_ids_by_filter(and_(*query_filters))
    db.execute(text("SET LOCAL statement_timeout TO DEFAULT"))
    return ids


def perform_smart_search(
    algoritme_query: schemas.algoritme_version.AlgoritmeQuery,
    db: Session,
    language: Language,
) -> schemas.AlgoritmeQueryResponse:
    _apply_search_statement_timeout(db)
    algoritme_version_repo = repositories.AlgoritmeVersionRepository(db)
    org_repo = repositories.OrganisationRepository(db)

    sort_option = algoritme_query.sort_option
    limit = algoritme_query.limit
    page = algoritme_query.page
    offset = (page - 1) * limit

    query_filters, selected_filters, searchtext = build_search_filters(
        algoritme_query, db, language, org_repo
    )

    # Last entry is the search filter!!
    filter_clause = and_(*query_filters)

    # Perform query
    results = algoritme_version_repo.get_published_by_filter(filter_clause, offset, limit)
    if len(results) == 0 and searchtext:
        # If a searchtext is given, we use similarity search in case of no results. Replace basic search on last entry:
        query_filters[-1] = get_similarity_search_clause(db, searchtext, language)
        filter_clause = and_(*query_filters)
        results = algoritme_version_repo.get_published_by_filter(filter_clause, offset, limit)

    # One CTE for the whole page rather than a tree walk per row -- see
    # OrganisationRepository.get_hierarchy_paths.
    hierarchy_paths = org_repo.get_hierarchy_paths([r.org_id for r in results])
    for result in results:
        result.hierarchy_path = hierarchy_paths.get(result.org_id, "")

    # Use efficient COUNT query instead of fetching all records
    total_count = algoritme_version_repo.get_count_by_filter(filter_clause)
    (
        org_filterdata,
        orgtype_filterdata,
    ) = org_repo.get_aggregated_organisations_by_filter_by_lang(
        filter_clause,
        sort_opt=sort_option,
        lang=language,
    )
    publicationcategory_filterdata = algoritme_version_repo.get_pubcat_by_filter_by_lang(
        filter_clause, lang=language
    )
    impact_assessment_filterdata = algoritme_version_repo.get_impact_assessments_by_filter_by_lang(
        filter_clause, lang=language
    )
    status_filterdata = algoritme_version_repo.get_status_by_filter_by_lang(
        filter_clause, lang=language
    )
    category_filterdata = algoritme_version_repo.get_category_by_filter_by_lang(
        filter_clause, lang=language
    )
    provider_filterdata = algoritme_version_repo.get_provider_by_filter_by_lang(
        filter_clause, lang=language
    )
    open_source_filterdata = algoritme_version_repo.get_open_source_by_filter_by_lang(
        filter_clause, lang=language
    )
    relatie_ministerie_filterdata = algoritme_version_repo.get_relatie_ministerie_by_filter_by_lang(
        filter_clause, lang=language
    )

    filter_data = schemas.AlgoritmeFilterData(
        organisation=org_filterdata,
        publicationcategory=publicationcategory_filterdata,
        impact_assessment=impact_assessment_filterdata,
        organisationtype=orgtype_filterdata,
        status=status_filterdata,
        category=category_filterdata,
        provider=provider_filterdata,
        relatie_ministerie=relatie_ministerie_filterdata,
        open_source=open_source_filterdata,
    )

    return schemas.AlgoritmeQueryResponse(
        results=results,
        total_count=total_count,
        filter_data=filter_data,
        selected_filters=selected_filters,
    )


def _has_custom_impact_assessment(
    impacttoetsen_grouping: list[dict], reverse_mapping: dict
) -> bool:
    """True if any entry's title doesn't map to one of the fixed standard impact-assessment
    titles -- i.e. this version carries at least one free-text ("Anders") assessment.
    """
    for assessment in impacttoetsen_grouping:
        enum_key = reverse_mapping.get(assessment.get("title"))
        if enum_key not in schemas.misc.standard_impact_assessment_titles:
            return True
    return False


def _other_impact_assessment_filter(db: Session, language: Language) -> ColumnElement[bool] | None:
    """Filter matching algorithms with at least one custom impact assessment, or ``None``
    if none match. Evaluated in Python (not SQL) since ``standard_impact_assessment_titles``
    is per-language application data, not a column value.
    """
    reverse_mapping = schemas.misc.reverse_impact_assessment_titles_mapping[language]
    stmt = select(
        models.AlgoritmeVersion.impacttoetsen_grouping,
        models.AlgoritmeVersion.algoritme_id,
    ).where(
        models.AlgoritmeVersion.language == language,
        models.AlgoritmeVersion.state == State.PUBLISHED,
    )
    matching_ids = [
        algoritme_id
        for impacttoetsen_grouping, algoritme_id in db.execute(stmt).all()
        if impacttoetsen_grouping is not None
        and _has_custom_impact_assessment(impacttoetsen_grouping, reverse_mapping)
    ]
    if not matching_ids:
        return None
    return models.AlgoritmeVersion.algoritme_id.in_(matching_ids)


def get_impact_assessment_filters(
    impact_assessment: schemas.ImpactAssessments,
    db: Session,
    language: Language,
) -> list[ColumnElement[bool]]:
    """
    Add filters for impact assessment to the query filters.

    Checks for the following pattern: ...{"<TITLE>": "<LINK>"}...
    """
    grouping_pattern_subfilter = cast(models.AlgoritmeVersion.impacttoetsen_grouping, String).like(
        "%{%:%}%"
    )
    ia_query_filters: list[ColumnElement[bool]]
    if impact_assessment == schemas.ImpactAssessments.NONE:
        ia_query_filters = [
            or_(
                models.AlgoritmeVersion.impacttoetsen_grouping.is_(None),
                not_(grouping_pattern_subfilter),
            )
        ]
    else:
        ia_query_filters = [grouping_pattern_subfilter]

    if impact_assessment in schemas.misc.standard_impact_assessment_titles:
        impact_label = standard_impact_assessment_titles_mapping[language][impact_assessment]
        ia_query_filters.append(
            models.AlgoritmeVersion.impacttoetsen_grouping.cast(JSONB).contains(
                [{"title": impact_label}]
            )
        )

    if impact_assessment == schemas.ImpactAssessments.OTHER:
        other_filter = _other_impact_assessment_filter(db, language)
        if other_filter is not None:
            ia_query_filters.append(other_filter)

    return ia_query_filters


def perform_suggestion_search(
    searchtext: str, db: Session, language: Language
) -> schemas.SearchSuggestionResponse:
    algoritme_version_repo = repositories.AlgoritmeVersionRepository(db)

    query_filters = []
    query_filters.append(models.AlgoritmeVersion.state == State.PUBLISHED)
    query_filters.append(models.AlgoritmeVersion.language == language)

    if searchtext:
        query_filters.append(get_basic_search_clause(searchtext, language))

    filter_clause = and_(*query_filters)

    results = algoritme_version_repo.get_published_by_filter(filter_clause)
    results = [schemas.SearchSuggestionAlgorithms(**dict(result)) for result in results]

    return schemas.SearchSuggestionResponse(algorithms=results)
