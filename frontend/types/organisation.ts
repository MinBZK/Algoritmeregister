import type { Algoritme } from './algoritme'
import type { components } from '.'
import type {
  OrganisationFilterData,
  OrganisationSelectedFilter,
} from './filter/organisation'

export interface OrganisationPage {
  contact_info: string
  about: string
  name: string
  show_page: boolean
  algoritme_versions: Algoritme[]
}

export type Organisation = components['schemas']['OrganisationOverview']

export type OrganisationMappingResult =
  components['schemas']['OrganisationMappingResult']

export type OrganisationSearchSuggestionResponse =
  components['schemas']['OrganisationSearchSuggestionResponse']

export const SuggestionState = {
  algorithms: 'algorithms',
  organisations: 'organisations',
  orgChoices: 'org-choices',
  empty: 'empty',
} as const

export type SuggestionStateValue =
  (typeof SuggestionState)[keyof typeof SuggestionState]

export interface OrganisationQueryResult {
  results: Organisation[]
  total_count: number
  filter_data: OrganisationFilterData
  selected_filters: OrganisationSelectedFilter[]
}

// Aliased from generated OpenAPI spec — drift here will now be caught at typecheck.
export type OrganisationCodeResponse =
  components['schemas']['OrganisationCodeResponse']

export type OrganisationRelationHierarchy =
  components['schemas']['OrganisationRelationHierarchy']

export type OrganisationRelationResponse =
  components['schemas']['OrganisationRelationResponse']

export type OrganisationChildRelationResponse =
  components['schemas']['OrganisationChildRelationResponse']
