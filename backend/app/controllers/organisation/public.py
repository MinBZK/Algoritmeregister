from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import ColumnElement, and_, func
from sqlalchemy.orm import Session

from app import models, schemas
from app.controllers.smart_search import _apply_search_statement_timeout
from app.core.org_type_mapping import get_orgtype_from_roo_type, org_type_mapping
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.crud.organisation import OrganisationRepository
from app.middleware import kc_settings
from app.schemas.algoritme_version import FilterData
from app.schemas.misc import Language, OrgType
from app.services.keycloak.repository import KeycloakRepository
from app.utils.create_dict import create_dict


def build_org_filter_data_by_lang(
    organisations: list[schemas.OrganisationOverview], language: Language
) -> list[schemas.FilterData]:
    orgtype_dict: dict[OrgType, int] = {}
    for org in organisations:
        orgtype = get_orgtype_from_roo_type(org.roo_type)
        orgtype_dict[orgtype] = orgtype_dict.get(orgtype, 0) + 1

    result = [
        FilterData(
            key=orgtype,
            label=org_type_mapping[language][orgtype],
            count=count,
        )
        for orgtype, count in orgtype_dict.items()
    ]
    result.sort(key=lambda x: (-x.count, x.label))
    return result


def get_basic_search_clause(searchtext: str, language: Language) -> ColumnElement[bool]:
    return models.OrganisationDetails.vector.op("@@")(
        func.websearch_to_tsquery(language.value, searchtext)
    )


def prep_search_for_query(search_query_value: str) -> str:
    adjusted_search_query = search_query_value.replace(" of ", " or ")
    return adjusted_search_query


def get_similarity_search_clause(
    db: Session, searchtext: str, language: Language
) -> ColumnElement[bool]:
    """
    Full text search query based on concatenation of a set of words from the 'words' table.
    The words are selected if their similarity is greater then the threshold when compared to the search value.
    """
    similarity_threshold = 0.4
    # similarity threshold is set to 0.4 because it returns good results

    subquery = (
        db.query(
            func.websearch_to_tsquery(language.value, func.string_agg(models.Words.word, " or "))
        )
        .filter(func.similarity(models.Words.word, searchtext) > similarity_threshold)
        .as_scalar()
    )
    return models.OrganisationDetails.vector.op("@@")(subquery)


def get_orgs_count(db: Session, language: Language) -> int:
    org_repo = OrganisationRepository(db)
    data = org_repo.get_overview_by_type_by_lang(
        type=None, lang=language, filter_clause=None, include_children=True
    )
    total_count = len(data)
    return total_count


def build_publishing_organisations_permonth(
    db: Session,
) -> list[schemas.OrganisationJoinedCount]:
    """Cumulative monthly "publicerende organisaties" trend for the dashboard.

    The trend counts exactly the same organisations as the public organisation page
    (:func:`get_orgs_count`): organisations with an own published NLD algorithm *or* a
    visible organisation page (``show_page``). So the line's final total always equals
    the organisation-page count.

    Organisations that actually published are dated at their first publication so the
    historical curve stays truthful. The remainder (``show_page``-only organisations
    with no publication) have no publication date — and the moment their page was
    filled in is not recorded anywhere — so there is no honest historical date for
    them. They are placed in the current month, which only lifts the present-day
    total to match the organisation page without inventing past history.
    """
    algo_repo = AlgoritmeVersionRepository(db)
    org_repo = OrganisationRepository(db)

    publish_dates = {
        org.org_id: org.create_dt for org in algo_repo.get_organisations_first_publish_date()
    }
    published_org_ids = org_repo.get_publishing_org_ids(Language.NLD)

    now = datetime.now(UTC)
    rows = [
        schemas.OrganisationJoinedDate(org_id=org_id, create_dt=publish_dates.get(org_id, now))
        for org_id in published_org_ids
    ]
    return [schemas.OrganisationJoinedCount(**entry) for entry in create_dict(rows)]


def get_orgs_by_query(
    db: Session, query: schemas.OrganisationQuery, language: Language
) -> schemas.OrganisationQueryResponse:
    _apply_search_statement_timeout(db)
    org_type = query.organisationtype
    page = query.page
    searchtext = query.searchtext
    if searchtext:
        searchtext = prep_search_for_query(searchtext)
    limit = min(query.limit, 20)
    offset = (page - 1) * limit

    filter_clauses = []
    selected_filters = []
    if org_type:
        selected_filters.append(
            schemas.SelectedFilters(
                key="organisationtype", value=org_type_mapping[language][org_type]
            )
        )
    if searchtext:
        selected_filters.append(schemas.SelectedFilters(key="searchtext", value=searchtext))
        filter_clauses.append(get_basic_search_clause(searchtext, language))
    filter_clause = and_(*filter_clauses)

    org_repo = OrganisationRepository(db)
    data = org_repo.get_overview_by_type_by_lang(
        org_type, language, filter_clause, include_children=True
    )

    if len(data) == 0 and searchtext:
        # If a searchtext is given, we use similarity search in case of no results. Replace basic search on last entry:
        filter_clauses[-1] = get_similarity_search_clause(db, searchtext, language)
        filter_clause = and_(*filter_clauses)
        data = org_repo.get_overview_by_type_by_lang(
            org_type, language, filter_clause, include_children=True
        )

    total_count = len(data)
    data.sort(key=lambda x: x.count, reverse=True)
    results = data[offset : offset + limit]
    organisationtype_filterdata = build_org_filter_data_by_lang(data, language)
    organisation_filterdata = [
        schemas.FilterData(
            label=org.name or "",
            key=org.org_id,
            count=org.count,
            has_children=org.has_children,
        )
        for org in data
    ]
    filter_data = schemas.OrganisationFilterData(
        organisationtype=organisationtype_filterdata,
        organisation=organisation_filterdata,
    )

    return schemas.OrganisationQueryResponse(
        results=results,
        total_count=total_count,
        filter_data=filter_data,
        selected_filters=selected_filters,
    )


def get_all_organisations_joined_date(
    db: Session,
) -> list[schemas.OrganisationJoinedDate]:
    """
    Returns a list of all organisations and their 'aansluitdatum';
    This is the date that the oldest account associated with them was first created.
    """
    kc_repo = KeycloakRepository(kc_settings)
    org_repo = OrganisationRepository(db)
    all_users = kc_repo.get_all()
    org_code_to_org_id = org_repo.get_org_code_to_org_id_mapping()

    organisation_oldest_date = {}
    for user in all_users:
        groups = user.groups
        created_at = user.created_at
        normalized_org_ids = set()
        for group in groups:
            org_id = org_code_to_org_id.get(group, group)
            normalized_org_ids.add(org_id)

        for org_id in normalized_org_ids:
            if (
                org_id not in organisation_oldest_date
                or created_at < organisation_oldest_date[org_id]
            ):
                organisation_oldest_date[org_id] = created_at
    formatted_organisation_dates = [
        schemas.OrganisationJoinedDate(org_id=org_id, create_dt=date)
        for org_id, date in organisation_oldest_date.items()
    ]
    return formatted_organisation_dates


def get_org_id_by_org_code(db: Session, org_code: str) -> schemas.OrganisationCodeResponse:
    org_repo = OrganisationRepository(db)
    org = org_repo.get_by_code(org_code)
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Kan corresponderende org_id niet vinden.",
        )

    return schemas.OrganisationCodeResponse(code=org.code, org_id=org.org_id)


def get_org_relation_based_on_org_id(
    db: Session, org_id: str
) -> schemas.OrganisationRelationResponse:
    org_repo = OrganisationRepository(db)
    org_relations = org_repo.get_org_relation_based_on_org_id(org_id)
    return org_relations


def get_org_child_relation_based_on_org_id(
    db: Session, lang: Language, org_id: str
) -> schemas.OrganisationChildRelationResponse:
    org_repo = OrganisationRepository(db)
    org_child_relations = org_repo.get_org_child_relation_based_on_org_id(org_id, lang)
    return org_child_relations
