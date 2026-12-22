from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi_cache.decorator import cache
from sqlalchemy.orm import Session

from app import crud as repositories
from app import schemas
from app.controllers.governmental_organisations import (
    get_governmental_organisations,
    get_zbo_organisations,
)
from app.controllers.jeugdzorgregios import get_jeugdzorgregios
from app.controllers.organisation.public import (
    build_publishing_organisations_permonth,
    get_all_organisations_joined_date,
)
from app.controllers.tax_collaborations import get_tax_collaborations
from app.core.settings import Settings
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.crud.organisation import OrganisationRepository
from app.middleware.middleware import get_db
from app.schemas.misc import Language, OrgType
from app.schemas.organization import OrganisationGovernmental, ZboOrganisationCount
from app.utils.create_dict import create_dict
from app.utils.logger import get_logger

router = APIRouter()
logger = get_logger(__name__)
env_settings = Settings()


@router.get("/organisation/top-20/{lang}")
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_top_20_orgs(
    db: Annotated[Session, Depends(get_db)],
    lang: Annotated[Language, Path()],
):
    org = OrganisationRepository(db)
    return org.get_top_20(lang)


@router.get(
    "/organisation/joined-permonth",
    response_model=list[schemas.OrganisationJoinedCount],
)
@cache(namespace="dashboard", expire=60 * 5)  # 5 minutes
def get_joined_organisations_permonth(db: Annotated[Session, Depends(get_db)]):
    orgs = get_all_organisations_joined_date(db)
    return create_dict(orgs)


@router.get(
    "/algorithm/published-permonth",
    response_model=list[schemas.AlgoritmeVersionEarliestPublishCount],
)
@cache(namespace="dashboard", expire=60 * 5)  # 5 minutes
def get_published_algorithmdescriptions_permonth(db: Annotated[Session, Depends(get_db)]):
    algo_repo = AlgoritmeVersionRepository(db)
    algorithms = algo_repo.get_all_published_first_version()
    return create_dict(algorithms)


@router.get(
    "/algorithm/status-permonth/{lang}",
    response_model=list[schemas.StatusTrendSeries],
)
@cache(namespace="dashboard", expire=60 * 5)  # 5 minutes
def get_status_counts_permonth(
    db: Annotated[Session, Depends(get_db)],
    lang: Annotated[Language, Path()],
):
    algo_version_repo = AlgoritmeVersionRepository(db)
    return algo_version_repo.get_status_counts_permonth(lang)


@router.get(
    "/algorithm/publication-categories-permonth/{lang}",
    response_model=list[schemas.PublicationCategoryTrendSeries],
)
@cache(namespace="dashboard", expire=60 * 5)  # 5 minutes
def get_publication_categories_permonth(
    db: Annotated[Session, Depends(get_db)],
    lang: Annotated[Language, Path()],
):
    algo_version_repo = AlgoritmeVersionRepository(db)
    return algo_version_repo.get_pubcat_counts_permonth(lang)


@router.get(
    "/organisation/publishing-permonth",
    response_model=list[schemas.OrganisationJoinedCount],
)
@cache(namespace="dashboard", expire=60 * 5)  # 5 minutes
def get_publishing_organisations_permonth(db: Annotated[Session, Depends(get_db)]):
    return build_publishing_organisations_permonth(db)


@router.get(
    "/algorithm/publication-categories/{lang}",
    response_model=list[schemas.PublicationCategoryCount],
)
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_publication_categories(
    db: Annotated[Session, Depends(get_db)],
    lang: Annotated[Language, Path()],
):
    algo_version_repo = AlgoritmeVersionRepository(db)
    return algo_version_repo.get_all_published_by_pubcat(lang)


@router.get("/organisation/municipalities", response_model=list[OrganisationGovernmental])
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_all_municipalities(db: Annotated[Session, Depends(get_db)]):
    return get_governmental_organisations(db, OrgType.gemeente)


@router.get("/organisation/provinces", response_model=list[OrganisationGovernmental])
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_all_provinces(db: Annotated[Session, Depends(get_db)]):
    return get_governmental_organisations(db, OrgType.provincie)


@router.get("/organisation/water-authorities", response_model=list[OrganisationGovernmental])
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_all_water_authorities(db: Annotated[Session, Depends(get_db)]):
    return get_governmental_organisations(db, OrgType.waterschap)


@router.get("/organisation/safety-regions", response_model=list[OrganisationGovernmental])
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_all_safety_regions(db: Annotated[Session, Depends(get_db)]):
    return get_governmental_organisations(db, OrgType.veiligheidsregio)


@router.get(
    "/organisation/environmental-services",
    response_model=list[OrganisationGovernmental],
)
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_all_environmental_services(db: Annotated[Session, Depends(get_db)]):
    return get_governmental_organisations(db, OrgType.omgevingsdienst)


@router.get("/organisation/zbo", response_model=list[ZboOrganisationCount])
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_all_zbo(db: Annotated[Session, Depends(get_db)]):
    return get_zbo_organisations(db)


@router.get(
    "/organisation/ggd-regions",
    response_model=list[OrganisationGovernmental],
)
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_all_ggd_regions(db: Annotated[Session, Depends(get_db)]):
    return get_governmental_organisations(db, OrgType.ggdregio)


@router.get(
    "/organisation/tax-collaborations",
    response_model=list[OrganisationGovernmental],
)
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_all_tax_collaborations(db: Annotated[Session, Depends(get_db)]):
    return get_tax_collaborations(db)


@router.get(
    "/organisation/jeugdzorgregios",
    response_model=list[OrganisationGovernmental],
)
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_all_jeugdzorgregios(db: Annotated[Session, Depends(get_db)]):
    return get_jeugdzorgregios(db)


@router.get(
    "/algorithm/national-organisations/{lang}",
    response_model=list[schemas.NationalOrganisationsCountDashboard],
)
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_national_organisations(
    db: Annotated[Session, Depends(get_db)],
    lang: Annotated[Language, Path()],
):
    org_repo = repositories.OrganisationRepository(db)
    return org_repo.get_overview_published_nat_org_public(lang)


@router.get(
    "/algorithm/publication-categories-per-ministry/{lang}",
    response_model=list[schemas.PublicationCategoryPerMinistryDashboard],
)
@cache(namespace="dashboard", expire=60 * 60)  # 1 hour
def get_publication_categories_per_ministry(
    db: Annotated[Session, Depends(get_db)],
    lang: Annotated[Language, Path()],
):
    org_repo = repositories.OrganisationRepository(db)
    return org_repo.get_overview_published_by_pubcat_per_ministry(lang)
