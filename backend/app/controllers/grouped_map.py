import pandas as pd
from sqlalchemy.orm import Session

from app.controllers.governmental_organisations import name_to_code
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.crud.organisation import OrganisationRepository
from app.schemas.misc import OrgType
from app.schemas.organization import OrganisationGovernmental
from etl.figures.controllers.joined_organisations import (
    get_all_organisations_joined_date,
)


def _load_groups_from_csv(
    csv_path: str,
) -> tuple[dict[str, OrganisationGovernmental], dict[str, list[str]]]:
    csv_data = pd.read_csv(csv_path, sep=";", encoding="utf-8", dtype=str).fillna("")

    aggregates: dict[str, OrganisationGovernmental] = {}
    members: dict[str, list[str]] = {}  # group name -> member GM#### statcodes

    for row in csv_data.itertuples(index=False):
        # CSV columns: name (0), org_id (1), gemeente_identifier (2)
        group_name = str(row[0])
        org_id = str(row[1])
        gemeente_identifier = str(row[2])

        if group_name not in aggregates:
            code = name_to_code(group_name, OrgType.regionaal_samenwerkingsorgaan)
            aggregates[group_name] = OrganisationGovernmental(
                name=group_name,
                # placeholder for the aggregate; overwritten per member on fan-out
                identifier=code,
                code=code,
                org_id=org_id,
            )
            members[group_name] = []

        members[group_name].append(gemeente_identifier)

    return aggregates, members


def _mark_joined_groups(by_org_id, known_org_ids, joined_organisations) -> None:
    for joined_org in joined_organisations:
        if joined_org.org_id in known_org_ids:
            by_org_id[joined_org.org_id].joined = True


def _add_group_published_counts(by_org_id, known_org_ids, all_published) -> None:
    for published in all_published:
        if published.org_id in known_org_ids:
            by_org_id[published.org_id].number_of_algorithmdescriptions += 1


def _apply_group_show_page(by_org_id, known_org_ids, db_orgs) -> None:
    for db_org in db_orgs:
        if db_org.org_id in known_org_ids:
            by_org_id[db_org.org_id].show_page = db_org.show_page


def _mark_known_in_roo(aggregates, roo_known_org_ids) -> None:
    # ROO is the golden standard — only groups whose org_id is ROO-sourced
    # (last_updated_dt_tooi set) are interactive; the rest are greyed out on the
    # map. Groups with empty/missing/non-ROO org_ids stay False. To un-grey a
    # group, its CSV org_id must match a ROO-known org_id — see the build
    # scripts in backend/etl/scripts/ for the maintenance flow.
    for agg in aggregates.values():
        agg.known_in_roo = bool(agg.org_id) and agg.org_id in roo_known_org_ids


def _fan_out_members(
    aggregates: dict[str, OrganisationGovernmental], members: dict[str, list[str]]
) -> list[OrganisationGovernmental]:
    result: list[OrganisationGovernmental] = []
    for group_name, agg in aggregates.items():
        for gemeente_identifier in members[group_name]:
            result.append(agg.model_copy(update={"identifier": gemeente_identifier}))
    return result


def get_grouped_map(db: Session, csv_path: str) -> list[OrganisationGovernmental]:
    """Build a grouped dashboard map (e.g. tax collaborations, jeugdzorgregio's).

    Reads a ``name;org_id;gemeente_identifier`` CSV and returns one
    ``OrganisationGovernmental`` per member gemeente. All members of the same
    group share the group's name / code / org_id / count / joined / show_page;
    the ``identifier`` field carries the gemeente CBS statcode (GM####) so the
    frontend can match it against the gemeentegrenzen GeoJSON.

    Groups are keyed by NAME, not org_id: many groups have no register org_id, so
    org_id cannot be the key. org_id is used only to look up joined / count /
    show_page from the database.
    """
    aggregates, members = _load_groups_from_csv(csv_path)

    # Map register org_id -> aggregate, only for groups that have one.
    by_org_id = {a.org_id: a for a in aggregates.values() if a.org_id}
    known_org_ids = set(by_org_id.keys())

    _mark_joined_groups(by_org_id, known_org_ids, get_all_organisations_joined_date(db))

    algoritme_version_repo = AlgoritmeVersionRepository(db)
    _add_group_published_counts(
        by_org_id, known_org_ids, algoritme_version_repo.get_all_published_first_version()
    )

    # Groups are stored as regionaal_samenwerkingsorgaan/overig.
    org_repo = OrganisationRepository(db)
    _apply_group_show_page(
        by_org_id, known_org_ids, org_repo.get_by_type(OrgType.regionaal_samenwerkingsorgaan)
    )
    _mark_known_in_roo(aggregates, org_repo.get_roo_known_org_ids())

    return _fan_out_members(aggregates, members)
