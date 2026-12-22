import type { components } from '.'
import { FastApiResponse } from '.'

export type FlowRole = components['schemas']['FlowStructureRole']
export type Flow = components['schemas']['FlowStructure']

export interface FlowResponse extends FastApiResponse {
  data: Flow
}
