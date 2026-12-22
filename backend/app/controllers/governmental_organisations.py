import re

import pandas as pd
from sqlalchemy.orm import Session

from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.crud.organisation import OrganisationRepository
from app.schemas.misc import OrgType
from app.schemas.organization import OrganisationGovernmental, ZboOrganisationCount
from app.utils.logger import get_logger
from etl.figures.controllers.joined_organisations import (
    get_all_organisations_joined_date,
)

logger = get_logger(__name__)


mapping_provinces: dict[str, str] = {"provincie-fryslân": "provincie-friesland"}
mapping_water_authorities: dict[str, str] = {
    "wetterskip-fryslân": "waterschap-friesland",
    "hoogheemraadschap-van-delfland": "hh-delfland",
    "waterschap-hunze-en-aas": "waterschap-hunze-aas",
}
mapping_environmental_services: dict[str, str] = {
    "omgevingsdienst-midden--en-west-brabant": "omgevingsdienst-west-brabant",
    "dcmr-milieudienst-rijnmond": "DCMR-milieudienst-rijnmond",
    "fryske-utfieringstsjinst-miljeu-en-omjouwing": "omgevingsdienst-friesland",
    "omgevingsdienst-midden-holland": "odmh",
}

mapping_safety_regions: dict[str, str] = {
    "veiligheidsregio-fryslân": "veiligheidsregio-friesland",
    "veiligheidsregio-noord--en-oost-gelderland": "veiligheidsregio-noord-en-oost-gelderland",
    "veiligheids--en-gezondheidsregio-gelderland-midden": "veiligheids-en-gezondheidsregio-gelderland-midden",
    "veiligheidsregio-midden--en-west-brabant": "veiligheidsregio-midden-en-west-brabant",
}

mapping_ggd_regions: dict[str, str] = {
    "ggd-fryslân": "ggd-friesland",
    "dienst-gezondheid-en-jeugd-zhz": "dienst-gezondheid-jeugd-zhz",
    "ggd-zaanstreek/waterland": "ggd-zaanstreek-waterland",
}


def name_to_code(name: str, org_type: OrgType) -> str:
    without_outer_whitespace = name.strip()
    replace_and_character = without_outer_whitespace.replace("&", "en").lower()
    with_dashes = replace_and_character.replace(" ", "-")
    without_forbidden = re.sub(r"[\(\)'\.,]", "", with_dashes)
    if org_type == OrgType.provincie:
        return mapping_provinces.get(without_forbidden, without_forbidden)
    elif org_type == OrgType.waterschap:
        return mapping_water_authorities.get(without_forbidden, without_forbidden)
    elif org_type == OrgType.omgevingsdienst:
        return mapping_environmental_services.get(without_forbidden, without_forbidden)
    elif org_type == OrgType.veiligheidsregio:
        return mapping_safety_regions.get(without_forbidden, without_forbidden)
    elif org_type == OrgType.ggdregio:
        return mapping_ggd_regions.get(without_forbidden, without_forbidden)

    return without_forbidden


_CSV_FILES_BY_ORG_TYPE = {
    OrgType.gemeente: "etl/figures/csv/Gemeenten.csv",
    OrgType.waterschap: "etl/figures/csv/Waterschappen.csv",
    OrgType.provincie: "etl/figures/csv/Provincies.csv",
    OrgType.omgevingsdienst: "etl/figures/csv/Omgevingsdiensten.csv",
    OrgType.veiligheidsregio: "etl/figures/csv/Veiligheidsregios.csv",
    OrgType.ggdregio: "etl/figures/csv/GGD-regios.csv",
}

# These three CSV-sourced types have no matching `Organisation.type` of their own in
# the DB -- they're all stored there under the generic regionaal_samenwerkingsorgaan
# type instead, so a DB lookup for any of them needs that type, plus the resulting
# rows filtered back down to just the CSV's own org_ids afterwards.
_REGIONAL_ORG_TYPES = (OrgType.omgevingsdienst, OrgType.veiligheidsregio, OrgType.ggdregio)


def _load_gov_organisations_from_csv(
    csv_file: str, org_type: OrgType
) -> dict[str, OrganisationGovernmental]:
    csv_data = pd.read_csv(csv_file, sep=";", encoding="utf-8")
    # To improve the number of loops, we start with a dictionary, and convert to a list later.
    all_gov_organisations: dict[str, OrganisationGovernmental] = {}
    for org in csv_data.itertuples():
        code = name_to_code(org[1], org_type)
        org_id = org[3] if len(org) > 3 else org[2]
        all_gov_organisations[org_id] = OrganisationGovernmental(
            name=org[1],
            identifier=org[2],
            code=code,
            org_id=org_id,
        )
    return all_gov_organisations


def governmental_organisations_from_csv(org_type: OrgType) -> dict[str, OrganisationGovernmental]:
    """Welke organisaties van deze soort bestaan er, los van de vraag of ze al een
    account of publicaties hebben. Apart van get_governmental_organisations omdat de
    verrijking daar Keycloak nodig heeft: wie alleen de namen wil, hoort niet te
    wachten op de admin-API en niet om te vallen als die er even niet is."""
    return _load_gov_organisations_from_csv(_CSV_FILES_BY_ORG_TYPE[org_type], org_type)


def _mark_joined_organisations(
    all_gov_organisations, all_gov_org_ids, joined_organisations
) -> None:
    for joined_org in joined_organisations:
        if joined_org.org_id in all_gov_org_ids:
            all_gov_organisations[joined_org.org_id].joined = True


def _add_published_counts(all_gov_organisations, all_gov_org_ids, all_published) -> None:
    for published in all_published:
        if published.org_id in all_gov_org_ids:
            all_gov_organisations[published.org_id].number_of_algorithmdescriptions += 1


def _apply_show_page(
    all_gov_organisations, all_gov_org_ids, db_gov_organisations, org_type
) -> None:
    if org_type in _REGIONAL_ORG_TYPES:
        db_gov_organisations = [
            gov_organisation
            for gov_organisation in db_gov_organisations
            if gov_organisation.org_id in all_gov_org_ids
        ]

    for gov_organisation in db_gov_organisations:
        if org_type == OrgType.gemeente and gov_organisation.org_id not in all_gov_org_ids:
            logger.error("Organisation with org_id %s not found", gov_organisation.org_id)
            continue
        all_gov_organisations[gov_organisation.org_id].show_page = gov_organisation.show_page


def get_governmental_organisations(
    db: Session, org_type: OrgType
) -> list[OrganisationGovernmental]:
    """
    For a given governmental organisation type, builds summaries containing:
    - joined status
    - number of published algorithm descriptions
    - whether a public page should be shown
    """
    all_gov_organisations = _load_gov_organisations_from_csv(
        _CSV_FILES_BY_ORG_TYPE[org_type], org_type
    )
    all_gov_org_ids = set(all_gov_organisations.keys())

    joined_organisations = get_all_organisations_joined_date(db)
    _mark_joined_organisations(all_gov_organisations, all_gov_org_ids, joined_organisations)

    algoritme_version_repo = AlgoritmeVersionRepository(db)
    all_published = algoritme_version_repo.get_all_published_first_version()
    _add_published_counts(all_gov_organisations, all_gov_org_ids, all_published)

    org_repo = OrganisationRepository(db)
    db_org_type = (
        OrgType.regionaal_samenwerkingsorgaan if org_type in _REGIONAL_ORG_TYPES else org_type
    )
    db_gov_organisations = org_repo.get_by_type(db_org_type)
    _apply_show_page(all_gov_organisations, all_gov_org_ids, db_gov_organisations, org_type)

    return list(all_gov_organisations.values())


def get_zbo_organisations(db: Session) -> list[ZboOrganisationCount]:
    return OrganisationRepository(db).get_zbo_with_counts()
