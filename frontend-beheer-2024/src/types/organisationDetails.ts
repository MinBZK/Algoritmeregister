import type { components } from '.'
import { FastApiResponse } from '.'

export type OrganisationDetails = components['schemas']['OrganisationDetailsDB']

export interface OrganisationDetailsResponse extends FastApiResponse {
  data: OrganisationDetails
}

export interface UpdateOrganisationDetailsResponse extends FastApiResponse {
  data: OrganisationDetails
}
