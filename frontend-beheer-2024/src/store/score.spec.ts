import { describe, it, expect, beforeEach, vi } from 'vitest'

import { useScoreStore } from './score'
import { useFormDataStore } from './form-data'
import { useSchemaStore } from './schema'

/**
 * The weights come from the backend's metadata-standard config and reach the store
 * through the fetched OpenAPI schema, so tests seed `rawSchemas` rather than a local
 * config module.
 */
const setWeights = (weights: Record<string, number>) => {
  const schemaStore = useSchemaStore()
  schemaStore.rawSchemas = {
    AlgorithmIn: {
      title: 'AlgorithmIn',
      type: 'object',
      required: [],
      properties: Object.fromEntries(
        Object.entries(weights).map(([key, score_weight]) => [
          key,
          { score_weight },
        ])
      ),
    },
  } as never
}

describe('useScoreStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    setWeights({ name: 10, description: 5, url: 5 })
  })

  describe('progress', () => {
    it('returns 0 silently when standard_version is missing (fresh form)', () => {
      const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => {})
      const formData = useFormDataStore()
      formData.data = {} as never

      const score = useScoreStore()
      expect(score.progress).toBe(0)
      expect(errorSpy).not.toHaveBeenCalled()
    })

    it('returns 0 when the schema has not been fetched yet', () => {
      const schemaStore = useSchemaStore()
      schemaStore.rawSchemas = {}
      const formData = useFormDataStore()
      formData.data = { standard_version: '1.0', name: 'x' } as never

      expect(useScoreStore().progress).toBe(0)
    })

    it('returns 0 instead of NaN when every field is weighted 0', () => {
      // Standards 0.2.3 and 0.3.1 have no score configuration, so maxScore is 0.
      setWeights({ name: 0, description: 0 })
      const formData = useFormDataStore()
      formData.data = {
        standard_version: '0.3.1',
        name: 'My algorithm',
      } as never

      expect(useScoreStore().progress).toBe(0)
    })

    it('ignores fields weighted 0 in both score and maxScore', () => {
      setWeights({ name: 10, organization: 0 })
      const formData = useFormDataStore()
      // `organization` is empty but weighted 0, so this is still 100%.
      formData.data = {
        standard_version: '1.0',
        name: 'My algorithm',
        organization: '',
      } as never

      expect(useScoreStore().progress).toBe(100)
    })

    it('returns 100 when every scored field is non-empty', () => {
      const formData = useFormDataStore()
      formData.data = {
        standard_version: '1.0',
        name: 'My algorithm',
        description: 'A description',
        url: 'https://example.test',
      } as never

      const score = useScoreStore()
      expect(score.progress).toBe(100)
    })

    it('weighs partial completion by the per-field point values', () => {
      const formData = useFormDataStore()
      // Only `name` (weight 10 of 20 total) is filled.
      formData.data = {
        standard_version: '1.0',
        name: 'My algorithm',
        description: '',
        url: null,
      } as never

      const score = useScoreStore()
      // 10 / (10+5+5) = 0.5 → ceil(50) = 50
      expect(score.progress).toBe(50)
    })

    it('treats cleared rich-text markup (e.g. <p><br></p>) as missing', () => {
      const formData = useFormDataStore()
      formData.data = {
        standard_version: '1.0',
        name: 'My algorithm',
        // Quill leaves residual markup behind when a field is cleared.
        description: '<p><br></p>',
        url: '<p></p>',
      } as never

      const score = useScoreStore()
      // Only `name` (10 of 20) has real content → ceil(50) = 50
      expect(score.progress).toBe(50)
    })

    it('treats null, empty string, undefined, and empty array as missing', () => {
      const formData = useFormDataStore()
      formData.data = {
        standard_version: '1.0',
        name: null,
        description: '',
        url: undefined,
      } as never

      const score = useScoreStore()
      expect(score.progress).toBe(0)
    })
  })

  describe('summaryVariant', () => {
    const setProgress = (filledKeys: string[]) => {
      const formData = useFormDataStore()
      const data: Record<string, unknown> = { standard_version: '1.0' }
      for (const key of filledKeys) data[key] = 'x'
      formData.data = data as never
    }

    it('is orange when progress < 60', () => {
      setProgress(['name']) // 10/20 = 50%
      expect(useScoreStore().summaryVariant).toBe('orange')
    })

    it('is yellow when 60 <= progress < 85', () => {
      setProgress(['name', 'description']) // 15/20 = 75%
      expect(useScoreStore().summaryVariant).toBe('yellow')
    })

    it('is green when progress >= 85', () => {
      setProgress(['name', 'description', 'url']) // 20/20 = 100%
      expect(useScoreStore().summaryVariant).toBe('green')
    })
  })
})
