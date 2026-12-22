import type { components } from '.'

export interface TemplateData {
  supplier: string
  templates: string[]
  open: boolean
}

export type TemplateSummary = components['schemas']['TemplateSummary']

export type StandardSupplier = components['schemas']['StandardSupplier']

export interface SupplierWithOpen extends StandardSupplier {
  isExpanded: boolean
}

export interface AlgorithmForm {
  name: string
  organization: string
  standard_version: any
  description_short: string

  [key: string]: any
}

export interface AlgoritmeVersionTemplate extends AlgorithmForm {
  id: string
  name: string
}
