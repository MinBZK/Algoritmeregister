import { describe, it, expect, beforeEach, vi } from 'vitest'

import { useFormDataStore } from './form-data'
import { buildRulesFromProperties } from '@/utils/form'
import type { FormFieldProperties } from '@/types/form'
import { useAuthStore } from './auth'
import { useSnackbarStore } from './snackbar'

vi.mock('@/services/algorithms', () => ({
  getAlgorithm: vi.fn(),
  updateAlgorithm: vi.fn(),
  createAlgorithm: vi.fn(),
  generatePreview: vi.fn(),
  removeAlgorithm: vi.fn(),
  getAlgorithmOwner: vi.fn(),
  getAvailableActions: vi.fn(),
  updateAlgorithmState: vi.fn(),
}))

// fetchData cascades into schemaStore.fetchSchema; resolve cleanly so we don't
// accidentally trigger snackbar side-effects from the schema store.
vi.mock('@/services', () => ({
  getMetaDataStandard: vi.fn().mockResolvedValue({
    data: { components: { schemas: {} } },
  }),
}))

vi.mock('@/router', () => ({
  default: { push: vi.fn() },
}))

vi.mock('@/utils', () => ({
  noOrgSelectedResponse: () => ({ status: 400, data: null }),
  unknownError: vi.fn(),
}))

const org = {
  id: 1,
  name: 'Gemeente X',
  code: 'X',
  org_id: 'gm0001',
  show_page: true,
  roo_type: 'gemeente',
  flow: 'ictu_last',
}

describe('useFormDataStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  describe('cleanedData', () => {
    it('filters out empty strings and empty arrays but keeps zeros, nulls, and false', () => {
      const store = useFormDataStore()
      store.data = {
        name: 'algo',
        empty_string: '',
        empty_array: [],
        zero: 0,
        falsy: false,
        nullish: null,
        filled_array: ['a'],
      } as never

      const cleaned = store.cleanedData as Record<string, unknown>
      expect(cleaned.name).toBe('algo')
      expect(cleaned.empty_string).toBeUndefined()
      expect(cleaned.empty_array).toBeUndefined()
      expect(cleaned.zero).toBe(0)
      expect(cleaned.falsy).toBe(false)
      expect(cleaned.nullish).toBeNull()
      expect(cleaned.filled_array).toEqual(['a'])
    })
  })

  describe('a rejected multi-select reaches the person filling in the form', () => {
    // The form generator builds this validator over every field; replicated
    // verbatim from FormGenerator.vue so the test covers the real path from
    // rule to error summary, not a stand-in.
    const editorFieldValidator =
      (
        properties: Record<string, FormFieldProperties>,
        data: Record<string, unknown>
      ) =>
      () => {
        const errors = []
        for (const [key, field] of Object.entries(properties)) {
          if (field.type === 'fixed') continue
          for (const rule of field.rules ?? []) {
            const result = rule(data[key] as never)
            if (result !== true) {
              errors.push({
                key,
                title: field.title ?? key,
                message: String(result),
              })
              break
            }
          }
        }
        return errors
      }

    const themeField = (): FormFieldProperties => {
      const field: FormFieldProperties = {
        title: 'Thema',
        type: 'multi-select',
        show_always: true,
        help_text: '',
        instructions: '',
        required: false,
        allowedItems: ['Verkeer', 'Zorg en gezondheid'],
      }
      field.rules = buildRulesFromProperties(field, 'category')
      return field
    }

    it('blocks saving and names the field, so the error is not silent', async () => {
      const store = useFormDataStore()
      const properties = { category: themeField() }
      // An empty entry alongside a valid one -- accepted before the rule was
      // fixed, because `.find()` returned a falsy entry and read as "no error".
      const data = { category: ['Verkeer', ''] }
      store.setValidator(async () => ({ valid: true }))
      store.setEditorFieldValidator(editorFieldValidator(properties, data))

      await expect(store.runValidation()).resolves.toBe(false)
      expect(store.editorFieldErrors).toEqual([
        {
          key: 'category',
          title: 'Thema',
          message: 'Selecteer alleen toegestane waardes.',
        },
      ])
      // FormGenerator renders the summary only while this flag is set.
      expect(store.forceShowErrors).toBe(true)
    })

    it('lets a clean selection through', async () => {
      const store = useFormDataStore()
      const properties = { category: themeField() }
      store.setValidator(async () => ({ valid: true }))
      store.setEditorFieldValidator(
        editorFieldValidator(properties, { category: ['Verkeer'] })
      )

      await expect(store.runValidation()).resolves.toBe(true)
      expect(store.editorFieldErrors).toEqual([])
    })
  })

  describe('validation bridges', () => {
    it('returns false when a custom component registers a field error', async () => {
      const store = useFormDataStore()
      store.setValidator(async () => ({ valid: true }))
      store.setComponentFieldError('impacttoetsen_grouping', {
        title: 'Impacttoetsen',
        message: 'Vul een geldige URL in die begint met https:// of http://',
      })

      await expect(store.runValidation()).resolves.toBe(false)
      expect(store.editorFieldErrors).toEqual([
        {
          key: 'impacttoetsen_grouping',
          title: 'Impacttoetsen',
          message: 'Vul een geldige URL in die begint met https:// of http://',
        },
      ])
    })

    it('does not duplicate a component error when the editor validator already reports the same field', () => {
      const store = useFormDataStore()
      store.setEditorFieldValidator(() => [
        {
          key: 'impacttoetsen_grouping',
          title: 'Impacttoetsen',
          message: 'Vul een geldige URL in die begint met https:// of http://',
        },
      ])
      store.setComponentFieldError('impacttoetsen_grouping', {
        title: 'Impacttoetsen',
        message: 'Vul een geldige URL in die begint met https:// of http://',
      })

      expect(store.collectEditorFieldErrors()).toHaveLength(1)
    })

    it('refreshes the summary error when a shown component error changes', () => {
      const store = useFormDataStore()

      store.setComponentFieldError('lawful_basis_grouping', {
        title: 'Verwijzingen wettelijke basis',
        message: 'Vul zowel de verwijzing als de link in.',
      })
      expect(store.collectEditorFieldErrors()).toEqual([
        {
          key: 'lawful_basis_grouping',
          title: 'Verwijzingen wettelijke basis',
          message: 'Vul zowel de verwijzing als de link in.',
        },
      ])

      store.setComponentFieldError('lawful_basis_grouping', {
        title: 'Verwijzingen wettelijke basis',
        message: 'Vul een geldige URL in die begint met https:// of http://',
      })

      expect(store.editorFieldErrors).toEqual([
        {
          key: 'lawful_basis_grouping',
          title: 'Verwijzingen wettelijke basis',
          message: 'Vul een geldige URL in die begint met https:// of http://',
        },
      ])
    })
  })

  describe('orgFromData', () => {
    it('returns the matching organisation from auth store by name', () => {
      const auth = useAuthStore()
      auth.organisations = [org] as never
      const store = useFormDataStore()
      store.data = { organization: 'Gemeente X' } as never

      expect(store.orgFromData).toEqual(org)
    })

    it('returns undefined when no organisation matches the data', () => {
      const auth = useAuthStore()
      auth.organisations = [org] as never
      const store = useFormDataStore()
      store.data = { organization: 'No such org' } as never

      expect(store.orgFromData).toBeUndefined()
    })
  })

  describe('fetchData', () => {
    it('populates data when both owner-lookup and fetch succeed', async () => {
      const { getAlgorithmOwner, getAlgorithm } =
        await import('@/services/algorithms')
      vi.mocked(getAlgorithmOwner).mockResolvedValue({ data: org } as never)
      vi.mocked(getAlgorithm).mockResolvedValue({
        data: { lars: 'l-1', name: 'My algo', standard_version: '1.0' },
      } as never)

      const store = useFormDataStore()
      await store.fetchData('l-1')

      expect(store.data.name).toBe('My algo')
      expect(store.loaded).toBe(true)
    })

    it('redirects with a "no access" snackbar on 403', async () => {
      const router = (await import('@/router')).default
      const { getAlgorithmOwner, getAlgorithm } =
        await import('@/services/algorithms')
      vi.mocked(getAlgorithmOwner).mockResolvedValue({ data: org } as never)
      vi.mocked(getAlgorithm).mockRejectedValue({ status: 403 })

      const store = useFormDataStore()
      const snackbar = useSnackbarStore()
      const addSpy = vi.spyOn(snackbar, 'add')

      await store.fetchData('l-1')

      expect(addSpy).toHaveBeenCalledTimes(1)
      expect(router.push).toHaveBeenCalledWith({ name: 'algorithm.index' })
    })

    it('redirects with a "not found" snackbar when owner lookup 404s', async () => {
      const router = (await import('@/router')).default
      const { getAlgorithmOwner } = await import('@/services/algorithms')
      vi.mocked(getAlgorithmOwner).mockRejectedValue({ status: 404 })

      const store = useFormDataStore()
      const snackbar = useSnackbarStore()
      const addSpy = vi.spyOn(snackbar, 'add')

      await store.fetchData('l-1')

      expect(addSpy).toHaveBeenCalledTimes(1)
      expect(router.push).toHaveBeenCalledWith({ name: 'algorithm.index' })
    })
  })

  describe('handleStateChange', () => {
    it('updates state and refreshes available actions on success', async () => {
      const { updateAlgorithmState, getAvailableActions } =
        await import('@/services/algorithms')
      vi.mocked(updateAlgorithmState).mockResolvedValue({} as never)
      vi.mocked(getAvailableActions).mockResolvedValue({
        data: [],
      } as never)

      const auth = useAuthStore()
      auth.organisations = [org] as never
      const store = useFormDataStore()
      store.data = { organization: 'Gemeente X', state: 'STATE_1' } as never

      const action = {
        key: 'release_to_2',
        label: 'release',
        enabled: true,
        origin_state: 'STATE_1',
        target_state: 'STATE_2',
      }
      await store.handleStateChange('l-1', action as never)

      expect(store.data.state).toBe('STATE_2')
      expect(updateAlgorithmState).toHaveBeenCalled()
      expect(getAvailableActions).toHaveBeenCalled()
    })
  })

  describe('handleRemove', () => {
    it('clears unsavedChanges and shows a success notification', async () => {
      const { removeAlgorithm } = await import('@/services/algorithms')
      vi.mocked(removeAlgorithm).mockResolvedValue({ data: null } as never)

      const auth = useAuthStore()
      auth.organisations = [org] as never
      const store = useFormDataStore()
      store.data = { organization: 'Gemeente X' } as never
      store.unsavedChanges = true
      const snackbar = useSnackbarStore()
      const addSpy = vi.spyOn(snackbar, 'add')

      await store.handleRemove('l-1')

      expect(store.unsavedChanges).toBe(false)
      expect(addSpy).toHaveBeenCalledTimes(1)
    })
  })

  describe('pruneData', () => {
    it('removes keys that are not in formProperties (except lars)', async () => {
      const { useSchemaStore } = await import('./schema')
      const schemaStore = useSchemaStore()
      Object.defineProperty(schemaStore, 'formProperties', {
        get: () => ({ name: {} }),
        configurable: true,
      })

      const store = useFormDataStore()
      store.data = {
        lars: 'l-1',
        name: 'kept',
        unknown_field: 'removed',
      } as never

      store.pruneData()
      expect(store.data.name).toBe('kept')
      expect(store.data.unknown_field).toBeUndefined()
      expect(store.data.lars).toBe('l-1')
    })
  })

  describe('handleSchemaSwap', () => {
    it('clears impacttoetsen when migrating from 0.4 to 1.0', () => {
      const store = useFormDataStore()
      store.data = { impacttoetsen: ['x'] } as never

      store.handleSchemaSwap('0.4', '1.0')
      expect(store.data.impacttoetsen).toBeNull()
    })

    it('is a no-op for other version pairs', () => {
      const store = useFormDataStore()
      store.data = { impacttoetsen: ['x'] } as never

      store.handleSchemaSwap('1.0', '0.4')
      expect(store.data.impacttoetsen).toEqual(['x'])
    })
  })
})
