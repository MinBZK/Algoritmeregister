import type { components } from '.'
import { FastApiResponse } from '.'
import type { AlgorithmForm } from './algorithm'

export type AlgorithmDescription = components['schemas']['TemplateSummary']
export type Supplier = components['schemas']['StandardSupplier']

export interface TemplateListResponse extends FastApiResponse {
  data: Supplier[]
}

export interface TemplateResponse extends FastApiResponse {
  data: AlgorithmForm
}
