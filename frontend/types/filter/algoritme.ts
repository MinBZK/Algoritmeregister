import type { FilterData, QueryBase } from '../filter'

export interface AlgoritmeFilterQuery {
  organisation?: string
  include_children?: string
  ministry?: string
  relatie_ministerie?: string
  publicationcategory?: string
  organisationtype?: string
  impact_assessment?: string
  status?: string
  category?: string
  provider?: string
  open_source?: string
}

export type AlgoritmeQuery = QueryBase & AlgoritmeFilterQuery

export interface AlgoritmeSelectedFilter {
  key: keyof AlgoritmeFilterQuery | 'searchtext'
  value?: string
}

export type AlgoritmeFilterData = {
  [
    K in Exclude<keyof AlgoritmeFilterQuery, 'include_children' | 'ministry'>
  ]: FilterData[]
}
