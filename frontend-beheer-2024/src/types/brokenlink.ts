import type { components } from '.'
import { FastApiResponse } from '.'

export type BrokenLink = components['schemas']['BrokenLink']
export type BrokenLinkSource = components['schemas']['BrokenLinkSource']

export interface BrokenLinkResponse extends FastApiResponse {
  data: BrokenLink[]
}
