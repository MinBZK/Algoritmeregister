from datetime import datetime

from pydantic import BaseModel, ConfigDict

from .algoritme_version import AlgoritmeVersionQuery
from .misc import Language


class OrganisationDetailsUpdatable(BaseModel):
    about: str | None = None
    contact_info: str | None = None

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class OrganisationDetailsContent(OrganisationDetailsUpdatable):
    name: str


class OrganisationDetailsIn(OrganisationDetailsContent):
    organisation_id: int
    language: Language


class OrganisationDetailsDB(OrganisationDetailsIn):
    id: int
    create_dt: datetime

    show_page: bool
    code: str
    org_id: str
    roo_type: str | None = None


class OrganisationRegisterData(BaseModel):
    """An organisation's public register data (ROO/TOOI): its type, its place in
    the hierarchy and its names, as the site's filters and dashboards use them.
    """

    type: str | None = None
    parent_id: str | None = None
    child_id: str | None = None
    roo_type: str | None = None
    part_of: str | None = None
    relation_with_ministry: str | None = None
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
    tooi_uri: str | None = None
    tooi_uri_regional_collaboration_body: str | None = None
    organisation_code: str | None = None
    kvk_number: str | None = None
    last_updated_dt_tooi: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class OrganisationDetailsExport(OrganisationDetailsContent, OrganisationRegisterData):
    language: Language
    code: str
    org_id: str
    show_page: bool


class OrganisationDetailsPage(OrganisationDetailsContent):
    show_page: bool
    algoritme_versions: list[AlgoritmeVersionQuery]
