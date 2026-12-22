import type { components } from '.'
import { FastApiResponse } from '.'

export type NationalOrganisationsCount =
  components['schemas']['NationalOrganisationsCount']

export interface NationalOrganisationsCountResponse extends FastApiResponse {
  data: NationalOrganisationsCount[]
}
