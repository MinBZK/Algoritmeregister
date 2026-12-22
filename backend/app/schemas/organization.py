from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app import schemas
from app.middleware.authorisation.config._base import Flow
from app.schemas.algoritme_version import FilterData

from .misc import OrgType


class OrganisationConfigIn(BaseModel):
    name: str
    code: str
    org_id: str
    roo_type: str | None = None
    flow: Flow


class OrganisationConfig(OrganisationConfigIn):
    show_page: bool
    id: int

    model_config = ConfigDict(from_attributes=True)


class OrganisationIn(BaseModel):
    code: str
    org_id: str
    roo_type: str | None = None
    show_page: bool
    flow: Flow
    official_name: str | None = None
    alternative_name: str | None = None
    abbreviation: str | None = None
    label: str | None = None
    official_name_with_type: str | None = None
    official_name_without_type: str | None = None
    official_name_for_sorting: str | None = None
    preferred_name_without_type: str | None = None
    preferred_name_including_type: str | None = None
    preferred_name_for_sorting: str | None = None
    tooi_alternative_name: str | None = None

    model_config = ConfigDict(from_attributes=True)


class OrganisationDB(OrganisationIn):
    id: int

    model_config = ConfigDict(from_attributes=True)


class OrganisationGrouping(BaseModel):
    roo_type: str | None = None
    name: str
    code: str
    org_id: str
    count: int
    has_navigable_children: bool = False
    descendant_algorithm_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class OrganisationOverview(BaseModel):
    code: str
    count: int
    name: str | None = None
    show_page: bool
    roo_type: str | None = None
    org_id: str
    has_children: bool | None = None

    model_config = ConfigDict(from_attributes=True)


class OrganisationTypeFilter(BaseModel):
    key: str
    type_label: str


class OrganisationFilterData(BaseModel):
    organisationtype: list[FilterData]
    organisation: list[FilterData] | None = None


class OrganisationQueryResponse(BaseModel):
    results: list[OrganisationOverview]
    total_count: int
    filter_data: OrganisationFilterData
    selected_filters: list[schemas.SelectedFilters]


class OrganisationQuery(BaseModel):
    page: int = Field(ge=1, default=1)
    limit: int = Field(ge=1, default=10, le=100)
    searchtext: str | None = Field(default=None, max_length=1_000)
    organisationtype: OrgType | None = Field(default=None, description="Example: OrgType.gemeente")


class OrganisationMappingResult(BaseModel):
    name: str
    code: str
    org_id: str | None = None
    show_page: bool | None = None
    count: int | None = None

    model_config = ConfigDict(from_attributes=True)


class OrganisationSearchSuggestionResponse(BaseModel):
    organisations: list[OrganisationMappingResult]


class GetOrganisationsResponse(BaseModel):
    organisations: list[OrganisationConfig]
    count: int


class OrganisationTop20(BaseModel):
    name: str
    count: int


class OrganisationCodeResponse(BaseModel):
    code: str
    org_id: str


class OrganisationRelationHierarchy(BaseModel):
    org_id: str
    name: str | None = None
    count: int | None = None
    has_children: bool | None = None


class OrganisationRelationResponse(BaseModel):
    org_id: str
    hierarchy_path: str
    hierarchy: list[OrganisationRelationHierarchy]


class OrganisationChildRelationResponse(OrganisationRelationHierarchy):
    children: list[OrganisationRelationHierarchy]


class OrganisationJoinedDate(BaseModel):
    org_id: str
    create_dt: datetime

    model_config = ConfigDict(from_attributes=True)


class OrganisationGovernmental(BaseModel):
    name: str
    identifier: str
    number_of_algorithmdescriptions: int = 0
    show_page: bool = False
    joined: bool = False
    code: str
    org_id: str
    # True when the organisation is known in ROO (sourced from the ROO/TOOI sync,
    # i.e. last_updated_dt_tooi is set). ROO is the golden standard: groups not
    # known in ROO are greyed out / non-interactive on the grouped maps. Orgs not
    # in ROO are never silently shown as active.
    known_in_roo: bool = False


class ZboOrganisationCount(BaseModel):
    name: str | None
    org_id: str
    count: int


class OrganisationJoinedCount(BaseModel):
    date: str
    count: int


class NationalOrganisationsCount(BaseModel):
    name: str
    Total: int
    KD: int
    UTO: int
    BOO: int
    Overig: int


class NationalOrganisationsCountDashboard(BaseModel):
    name: str
    display_name: str
    Total: int
    KD: int
    Agentschap: int
    Overig: int
    org_id: str | None = None


class PublicationCategoryPerMinistryDashboard(BaseModel):
    # One row per ministry: the total number of published algorithm descriptions rolling up
    # to the ministry, broken down by the three publication categories (high-risk AI systems,
    # impactful, other). The ``*_value`` fields carry the exact per-language stored
    # ``publication_category`` string, used to build the ``?publicationcategory=``
    # click-through link.
    name: str
    display_name: str
    org_id: str | None = None
    total: int
    high_risk: int
    impactful: int
    other: int
    high_risk_value: str
    impactful_value: str
    other_value: str


class OrganisationNameMatch(BaseModel):
    code: str
    org_id: str
    name: str
    score: float
