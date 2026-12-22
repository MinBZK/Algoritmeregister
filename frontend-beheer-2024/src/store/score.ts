// Store for managing the algorithms that the user has access to.

import { useFormDataStore } from './form-data'
import { useSchemaStore } from './schema'
import type { AlgorithmInSchema } from '@/types/openapi'
import { countWithoutHTMLTags } from '@/utils/editor'

/**
 * A field counts toward completeness only when it holds real content.
 * Rich-text fields keep residual markup (e.g. `<p><br></p>`) after being
 * cleared, so for strings we measure the text content with tags/whitespace
 * stripped; arrays (multi-selects, grouping fields) must be non-empty.
 */
function isFieldFilled(value: unknown): boolean {
  if (value === null || value === undefined) return false
  if (typeof value === 'string') return countWithoutHTMLTags(value) > 0
  if (Array.isArray(value)) return value.length > 0
  return true
}

export const useScoreStore = defineStore('score', () => {
  const progress = computed<number>(() => {
    const formDataStore = useFormDataStore()
    const schemaStore = useSchemaStore()
    const data = formDataStore.data
    // No data yet (e.g. on a freshly opened "new algorithm" form) — silent 0.
    if (!data.standard_version) {
      return 0
    }

    // `score_weight` comes from the backend's metadata-standard config
    // (app/schemas/config/v<version>.json), the same source the dashboard's
    // "Mate van compleetheid" counts against — so the two cannot disagree.
    const schema = schemaStore.rawSchemas.AlgorithmIn as
      | AlgorithmInSchema
      | undefined
    if (!schema) {
      // Schema not fetched yet; the form renders behind `schemaStore.loaded`.
      return 0
    }

    let score = 0
    let maxScore = 0
    Object.entries(schema.properties).forEach(([key, property]) => {
      const weight = property.score_weight ?? 0
      maxScore += weight
      if (isFieldFilled(data[key])) score += weight
    })
    // Standards without a score configuration (0.2.3, 0.3.1) weigh everything 0;
    // report 0 rather than dividing by zero into NaN.
    if (maxScore === 0) return 0
    return Math.ceil((score / maxScore) * 100)
  })

  const summaryVariant = computed<'orange' | 'yellow' | 'green'>(() => {
    if (progress.value < 60) return 'orange'
    if (progress.value < 85) return 'yellow'
    return 'green'
  })

  return { progress, summaryVariant }
})
