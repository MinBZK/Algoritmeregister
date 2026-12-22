import type { FilterData, QueryBase } from '../filter'

export interface OrganisationFilterQuery {
  organisationtype?: string
  organisation?: string
}

export type OrganisationQuery = QueryBase & OrganisationFilterQuery

export interface OrganisationSelectedFilter {
  key: keyof OrganisationFilterQuery | 'searchtext'
  value?: string
}

export type OrganisationFilterData = {
  [K in keyof OrganisationFilterQuery]: FilterData[]
}
