// Store for managing the algorithms that the user has access to.

import { getMetaDataStandard } from '@/services'
import type {
  OpenApiSchema,
  EnumSchema,
  ArraySchema,
  ArrayOptionalSchema,
  AlgorithmInSchema,
  ObjectSchema,
} from '@/types/openapi'
import { FormFieldProperties, FormProperties } from '@/types/form'
import { notifications } from '@/config/notifications'
import { buildRulesFromProperties } from '@/utils/form'
import { useAuthStore } from './auth'
import { useFormDataStore } from './form-data'
import { useSnackbarStore } from './snackbar'

type MainSchemaValue = AlgorithmInSchema['properties'][string]
type SchemaMap = { [key: string]: OpenApiSchema }

// ArraySchema/ObjectSchema branch of deriveTypeAndAllowedItems: the referenced item schema
// is either an enum (multi-select) or an object (list-with-links, 1.0 only).
function deriveArrayType(
  v: ArraySchema | ArrayOptionalSchema,
  formFieldProperties: FormFieldProperties,
  rawSchemas: SchemaMap
): string[] | undefined {
  const schema = v.anyOf[0]?.items.$ref.split('/').slice(-1)[0]
  if (v.anyOf[0]?.items.$ref.includes('Enum', 27)) {
    // ArraySchema, multi-select enumeration
    formFieldProperties['type'] = 'multi-select'
    formFieldProperties['maxItems'] = (v as ArraySchema).maxItems
    return (rawSchemas[schema] as EnumSchema).enum
  }
  if (v.anyOf[0]?.items.$ref.includes('Object', 27)) {
    // ObjectSchema. Only works for 1.0
    const schemaData = rawSchemas[schema] as ObjectSchema
    const titleProperty = schemaData.properties?.title
    const recommendedItems =
      titleProperty && 'recommended_items' in titleProperty
        ? titleProperty.recommended_items
        : undefined
    formFieldProperties['recommendedItems'] = recommendedItems
    formFieldProperties['columnOneLabel'] = schemaData.properties?.title?.title
    formFieldProperties['columnTwoLabel'] = schemaData.properties?.link?.title
    formFieldProperties['type'] = 'list-with-links'
  }
  return undefined
}

// Sets the field's `type` (and related properties) from its schema shape, mutating
// `formFieldProperties` in place. Returns the field's allowed values, if any.
function deriveTypeAndAllowedItems(
  v: MainSchemaValue,
  formFieldProperties: FormFieldProperties,
  rawSchemas: SchemaMap
): string[] | undefined {
  let allowedItems
  if (v.field_type == 'enum' && v.$ref) {
    // EnumReferenceSchema, single select enumeration
    const schema = v.$ref.split('/').slice(-1)[0]
    allowedItems = (rawSchemas[schema] as EnumSchema).enum
    formFieldProperties['type'] = 'select'
  }
  if (v.field_type == 'enum' && v.anyOf) {
    // EnumStandardVersion
    const schema = v.anyOf[0]?.$ref.split('/').slice(-1)[0]
    allowedItems = (rawSchemas[schema] as EnumSchema).enum
  } else if (v.field_type == 'string') {
    // StringSchema
    formFieldProperties['maxLength'] = v.max_length_without_html
    if (v.allowed_html_tags) {
      formFieldProperties['allowedHtmlTags'] = v.allowed_html_tags
      formFieldProperties['type'] = 'rich-textarea'
    } else {
      formFieldProperties['type'] = 'textarea'
    }
  } else if (v.field_type == 'array') {
    // ArraySchema or ObjectSchema
    allowedItems = deriveArrayType(v, formFieldProperties, rawSchemas)
  }
  return allowedItems
}

// A handful of fields need behaviour beyond what their schema shape says. Mutates
// `formFieldProperties`/`dataStore` in place; returns a replacement allowed-items list
// where applicable (only `organization` ever produces one).
function applyKeySpecificOverrides(
  key: string,
  formFieldProperties: FormFieldProperties,
  authStore: ReturnType<typeof useAuthStore>,
  dataStore: ReturnType<typeof useFormDataStore>
): string[] | undefined {
  if (key == 'organization') {
    // Matching the organisation with selectedOrg fixes the value.
    if (dataStore.data.organization === authStore.selectedOrg?.name) {
      formFieldProperties['fixedValue'] = dataStore.data.organization
      formFieldProperties['type'] = 'fixed'
      return undefined
    }
    formFieldProperties['type'] = 'select'
    return authStore.organisations.map((org) => org.name)
  }
  if (key == 'org_id') {
    const fixedValue = dataStore.data.org_id || authStore.selectedOrg?.org_id
    formFieldProperties['fixedValue'] = fixedValue
    formFieldProperties['type'] = 'fixed'
    dataStore.data[key] = fixedValue
    return undefined
  }
  if (key == 'name') {
    formFieldProperties['type'] = 'name-textarea'
  }
  return undefined
}

function finalizeAllowedItems(
  formFieldProperties: FormFieldProperties,
  allowedItems: string[] | undefined,
  dataStore: ReturnType<typeof useFormDataStore>,
  key: string
) {
  if (!allowedItems) return
  if (allowedItems.length == 1) {
    formFieldProperties['type'] = 'fixed'
    formFieldProperties['fixedValue'] = allowedItems[0]
    delete formFieldProperties.allowedItems
    dataStore.data[key] = formFieldProperties['fixedValue']
  } else {
    formFieldProperties['allowedItems'] = allowedItems
  }
}

export const useSchemaStore = defineStore('schema', () => {
  const rawSchemas = ref<{ [key: string]: OpenApiSchema }>({})
  const loadedSchema = ref<string>('')
  const loaded = ref<boolean>(true)

  const formProperties = computed<FormProperties>(() => {
    const authStore = useAuthStore()
    if (!rawSchemas.value.AlgorithmIn) return {}
    if (authStore.organisations.length == 0) return {}
    const dataStore = useFormDataStore()

    const mainSchema = rawSchemas.value.AlgorithmIn as AlgorithmInSchema
    const hiddenFields = ['publication_dt', 'lars']
    const formProperties = Object.fromEntries(
      Object.entries(mainSchema.properties).flatMap(([key, v]) => {
        if (hiddenFields.includes(key)) return []
        // Build properties per field based on values in AlgorithmIn schema.
        const required = mainSchema.required.includes(key)
        const formFieldProperties = {
          ...v,
          required,
        } as FormFieldProperties

        let allowedItems = deriveTypeAndAllowedItems(
          v,
          formFieldProperties,
          rawSchemas.value
        )
        const overrideAllowedItems = applyKeySpecificOverrides(
          key,
          formFieldProperties,
          authStore,
          dataStore
        )
        if (overrideAllowedItems) allowedItems = overrideAllowedItems

        finalizeAllowedItems(formFieldProperties, allowedItems, dataStore, key)

        formFieldProperties['rules'] = buildRulesFromProperties(
          formFieldProperties,
          key,
          () => dataStore.data
        )

        return [[key, formFieldProperties]]
      })
    )
    return formProperties
  })

  async function fetchSchema(version: string): Promise<void> {
    const snackbarStore = useSnackbarStore()
    loaded.value = false
    rawSchemas.value = {}
    loadedSchema.value = ''
    try {
      const data = (await getMetaDataStandard(version)).data
      rawSchemas.value = data.components.schemas
      loadedSchema.value = version
    } catch (error) {
      console.error(error)
      snackbarStore.add(notifications.fetchMetadataError)
    } finally {
      loaded.value = true
    }
  }

  return { rawSchemas, loadedSchema, loaded, formProperties, fetchSchema }
})
