import { describe, it, expect, beforeEach, vi } from 'vitest'

import { useSchemaStore } from './schema'
import { useAuthStore } from './auth'
import { useFormDataStore } from './form-data'
import { useSnackbarStore } from './snackbar'

vi.mock('@/services', () => ({
  getMetaDataStandard: vi.fn(),
}))

vi.mock('@/utils/form', () => ({
  buildRulesFromProperties: () => [],
}))

describe('useSchemaStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  describe('formProperties', () => {
    it('returns {} when no AlgorithmIn schema is loaded', () => {
      const schema = useSchemaStore()
      expect(schema.formProperties).toEqual({})
    })

    it('returns {} when the user has no organisations', () => {
      const auth = useAuthStore()
      auth.organisations = []
      const schema = useSchemaStore()
      schema.rawSchemas = {
        AlgorithmIn: { properties: {}, required: [] },
      } as never
      expect(schema.formProperties).toEqual({})
    })

    it('builds string-field properties as a textarea', () => {
      const auth = useAuthStore()
      auth.organisations = [
        {
          id: 1,
          name: 'X',
          code: 'X',
          org_id: 'gm0001',
          show_page: true,
        } as never,
      ]
      const formData = useFormDataStore()
      formData.data = { organization: 'X' } as never

      const schema = useSchemaStore()
      schema.rawSchemas = {
        AlgorithmIn: {
          properties: {
            description: {
              field_type: 'string',
              max_length_without_html: 500,
              allowed_html_tags: null,
              title: 'Description',
            },
          },
          required: ['description'],
        },
      } as never

      const props = schema.formProperties
      expect(props.description).toBeDefined()
      expect(props.description?.type).toBe('textarea')
      expect(props.description?.required).toBe(true)
      expect(props.description?.maxLength).toBe(500)
    })

    it('marks the organization field as fixed when it matches the selected org', () => {
      const auth = useAuthStore()
      const org = {
        id: 1,
        name: 'Gemeente X',
        code: 'X',
        org_id: 'gm0001',
        show_page: true,
      }
      auth.organisations = [org as never]
      auth.selectedOrg = org as never
      const formData = useFormDataStore()
      formData.data = { organization: 'Gemeente X' } as never

      const schema = useSchemaStore()
      schema.rawSchemas = {
        AlgorithmIn: {
          properties: {
            organization: { field_type: 'string', title: 'Org' },
          },
          required: ['organization'],
        },
      } as never

      const props = schema.formProperties
      expect(props.organization?.type).toBe('fixed')
      expect(props.organization?.fixedValue).toBe('Gemeente X')
    })
  })

  describe('formProperties — field-type branches', () => {
    const baseAuth = (overrides: Record<string, unknown> = {}) => {
      const auth = useAuthStore()
      const org = {
        id: 1,
        name: 'Gemeente X',
        code: 'X',
        org_id: 'gm0001',
        show_page: true,
        ...overrides,
      }
      auth.organisations = [org as never]
      auth.selectedOrg = org as never
      return org
    }

    const makeSchema = (
      mainSchemaProperties: Record<string, unknown>,
      extraSchemas: Record<string, unknown> = {},
      required: string[] = []
    ) => {
      const schema = useSchemaStore()
      schema.rawSchemas = {
        AlgorithmIn: {
          properties: mainSchemaProperties,
          required,
        },
        ...extraSchemas,
      } as never
      return schema
    }

    it('treats a $ref enum field as a single-select with allowedItems from the referenced enum', () => {
      baseAuth()
      const formData = useFormDataStore()
      formData.data = {} as never
      const schema = makeSchema(
        {
          publication_category: {
            field_type: 'enum',
            $ref: '#/components/schemas/PublicationCategoryEnum',
            title: 'Publication category',
          },
        },
        {
          PublicationCategoryEnum: { enum: ['Impactvol', 'Hoog risico'] },
        }
      )

      const props = schema.formProperties
      expect(props.publication_category?.type).toBe('select')
      expect(props.publication_category?.allowedItems).toEqual([
        'Impactvol',
        'Hoog risico',
      ])
    })

    it('locks an enum to a fixed value when the referenced enum has exactly one entry', () => {
      baseAuth()
      const formData = useFormDataStore()
      formData.data = {} as never
      const schema = makeSchema(
        {
          standard_version: {
            field_type: 'enum',
            $ref: '#/components/schemas/StandardVersionEnum',
            title: 'Standard version',
          },
        },
        {
          StandardVersionEnum: { enum: ['1.0'] },
        }
      )

      const props = schema.formProperties
      expect(props.standard_version?.type).toBe('fixed')
      expect(props.standard_version?.fixedValue).toBe('1.0')
      // Single-item enums must not also expose allowedItems
      expect(props.standard_version?.allowedItems).toBeUndefined()
    })

    it('treats a string field with allowed_html_tags as rich-textarea', () => {
      baseAuth()
      const formData = useFormDataStore()
      formData.data = {} as never
      const schema = makeSchema({
        description: {
          field_type: 'string',
          max_length_without_html: 500,
          allowed_html_tags: ['p', 'strong'],
          title: 'Description',
        },
      })

      const props = schema.formProperties
      expect(props.description?.type).toBe('rich-textarea')
      expect(props.description?.allowedHtmlTags).toEqual(['p', 'strong'])
      expect(props.description?.maxLength).toBe(500)
    })

    it('marks the name field as name-textarea (the route-collision-aware textarea)', () => {
      baseAuth()
      const formData = useFormDataStore()
      formData.data = {} as never
      const schema = makeSchema({
        name: {
          field_type: 'string',
          max_length_without_html: 100,
          allowed_html_tags: null,
          title: 'Name',
        },
      })

      expect(schema.formProperties.name?.type).toBe('name-textarea')
    })

    it('fixes org_id to the selected organisation when not already set in form data', () => {
      const org = baseAuth()
      const formData = useFormDataStore()
      formData.data = {} as never
      const schema = makeSchema({
        org_id: { field_type: 'string', title: 'Org id' },
      })

      const props = schema.formProperties
      expect(props.org_id?.type).toBe('fixed')
      expect(props.org_id?.fixedValue).toBe(org.org_id)
    })

    it('honours an existing org_id in form data over the selected organisation', () => {
      baseAuth()
      const formData = useFormDataStore()
      formData.data = { org_id: 'override-id' } as never
      const schema = makeSchema({
        org_id: { field_type: 'string', title: 'Org id' },
      })

      expect(schema.formProperties.org_id?.fixedValue).toBe('override-id')
    })

    it('treats an array field referencing an enum as multi-select with allowedItems', () => {
      baseAuth()
      const formData = useFormDataStore()
      formData.data = {} as never
      const schema = makeSchema(
        {
          lawful_basis_grouping: {
            field_type: 'array',
            maxItems: 5,
            anyOf: [
              {
                items: { $ref: '#/components/schemas/LawfulBasisGroupingEnum' },
              },
            ],
            title: 'Lawful basis',
          },
        },
        {
          LawfulBasisGroupingEnum: { enum: ['AVG art. 6', 'AVG art. 9'] },
        }
      )

      const props = schema.formProperties
      expect(props.lawful_basis_grouping?.type).toBe('multi-select')
      expect(props.lawful_basis_grouping?.maxItems).toBe(5)
      expect(props.lawful_basis_grouping?.allowedItems).toEqual([
        'AVG art. 6',
        'AVG art. 9',
      ])
    })

    it('treats an array field referencing an object as list-with-links (1.0 only)', () => {
      baseAuth()
      const formData = useFormDataStore()
      formData.data = {} as never
      const schema = makeSchema(
        {
          source_data_grouping: {
            field_type: 'array',
            anyOf: [
              {
                items: {
                  $ref: '#/components/schemas/SourceDataGroupingObject',
                },
              },
            ],
            title: 'Source data',
          },
        },
        {
          SourceDataGroupingObject: {
            type: 'object',
            properties: {
              title: { title: 'Titel', recommended_items: ['Voorbeeld'] },
              link: { title: 'Link' },
            },
          },
        }
      )

      const props = schema.formProperties
      expect(props.source_data_grouping?.type).toBe('list-with-links')
      expect(props.source_data_grouping?.columnOneLabel).toBe('Titel')
      expect(props.source_data_grouping?.columnTwoLabel).toBe('Link')
      expect(props.source_data_grouping?.recommendedItems).toEqual([
        'Voorbeeld',
      ])
      // Not an enum, so there is no single allowedItems list to collapse to "fixed".
      expect(props.source_data_grouping?.allowedItems).toBeUndefined()
    })
  })

  describe('fetchSchema', () => {
    it('populates rawSchemas and loadedSchema on success', async () => {
      const { getMetaDataStandard } = await import('@/services')
      vi.mocked(getMetaDataStandard).mockResolvedValue({
        data: {
          components: {
            schemas: { AlgorithmIn: { properties: {}, required: [] } },
          },
        },
      } as never)

      const schema = useSchemaStore()
      await schema.fetchSchema('1.0')

      expect(schema.loadedSchema).toBe('1.0')
      expect(schema.rawSchemas.AlgorithmIn).toBeDefined()
      expect(schema.loaded).toBe(true)
    })

    it('shows a snackbar error on failure and resets loaded', async () => {
      const { getMetaDataStandard } = await import('@/services')
      vi.mocked(getMetaDataStandard).mockRejectedValue(new Error('boom'))
      vi.spyOn(console, 'error').mockImplementation(() => {})

      const schema = useSchemaStore()
      const snackbar = useSnackbarStore()
      const addSpy = vi.spyOn(snackbar, 'add')

      await schema.fetchSchema('1.0')

      expect(addSpy).toHaveBeenCalledTimes(1)
      expect(schema.loaded).toBe(true)
      expect(schema.loadedSchema).toBe('')
    })
  })
})
