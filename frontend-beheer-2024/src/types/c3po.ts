import type { components } from '.'
import { FastApiResponse } from '@/types/index'

interface Result {
  label: string
  suggestion: string | null
}

// Backend RuleResults types `result` as the loose union `string | list | dict | null`.
// In practice C3PO returns the object form; we narrow it here so consumers can
// access `result.suggestion` without runtime checks. Other fields are aliased
// from the generated schema so renames break the build.
export type LanguageRule = Omit<
  components['schemas']['RuleResults'],
  'result'
> & {
  result: Result | null
}

export interface C3poResponse extends FastApiResponse {
  rules: {
    data: LanguageRule[]
  }
}
