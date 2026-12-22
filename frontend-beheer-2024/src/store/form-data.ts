// Store for managing the algorithms that the user has access to.

import { useAuthStore } from './auth'
import { useSchemaStore } from './schema'
import { Notification, useSnackbarStore } from './snackbar'
import {
  getAlgorithm,
  updateAlgorithm,
  createAlgorithm,
  generatePreview,
  removeAlgorithm,
  getAlgorithmOwner,
  getAvailableActions,
  updateAlgorithmState,
} from '@/services/algorithms'
import {
  AlgorithmForm,
  CreateAlgorithmResponse,
  RemoveAlgorithmResponse,
  UpdateAlgorithmResponse,
  NoOrgResponse,
  StateChangeAction,
} from '@/types/algorithm'
import { notifications } from '@/config/notifications'
import { Organisation } from '@/types/organisation'
import { noOrgSelectedResponse, unknownError } from '@/utils'
import type { BackendRequestError, ValidationErrorDetail } from '@/types'
import router from '@/router'

function handleValidationError(
  response: BackendRequestError,
  snackbarStore: ReturnType<typeof useSnackbarStore>,
  schemaStore: ReturnType<typeof useSchemaStore>,
  validationNotification: Notification,
  genericNotification: Notification
): void {
  if (response.status === 422) {
    const details = response.data as ValidationErrorDetail[]
    const errorList = details.map(
      (error) => schemaStore.formProperties[String(error.loc[1])]!.title
    )
    snackbarStore.add({
      ...validationNotification,
      list: errorList,
    })
  } else {
    snackbarStore.add(genericNotification)
  }
}

export type EditorFieldError = { key: string; title: string; message: string }

export const useFormDataStore = defineStore('form-data', () => {
  const data = ref<AlgorithmForm>({})
  const availableActions = ref<StateChangeAction[]>([])
  const loaded = ref(true)
  const saving = ref(false)
  const previewLoading = ref(false)
  const unsavedChanges = ref(false)
  const formIsValid = ref(true)
  const editorFieldErrors = ref<EditorFieldError[]>([])
  const componentFieldErrors = ref<Record<string, EditorFieldError>>({})
  const forceShowErrors = ref(false)
  const triggerValidation = ref<(() => Promise<{ valid: boolean }>) | null>(
    null
  )
  const editorFieldValidator = ref<(() => EditorFieldError[]) | null>(null)

  function setValidator(fn: () => Promise<{ valid: boolean }>) {
    triggerValidation.value = fn
  }

  function setEditorFieldValidator(fn: () => EditorFieldError[]) {
    editorFieldValidator.value = fn
  }

  function setComponentFieldError(
    key: string,
    error: Omit<EditorFieldError, 'key'> | null
  ) {
    if (error) {
      componentFieldErrors.value[key] = { key, ...error }
    } else {
      delete componentFieldErrors.value[key]
    }

    if (forceShowErrors.value || editorFieldErrors.value.length > 0) {
      collectEditorFieldErrors()
    }
  }

  function collectEditorFieldErrors(): EditorFieldError[] {
    const errors = editorFieldValidator.value?.() ?? []
    for (const error of Object.values(componentFieldErrors.value)) {
      if (!errors.some((existingError) => existingError.key === error.key)) {
        errors.push(error)
      }
    }
    editorFieldErrors.value = errors
    forceShowErrors.value = errors.length > 0
    return errors
  }

  async function runValidation(): Promise<boolean> {
    let valid = true
    if (triggerValidation.value) {
      const result = await triggerValidation.value()
      valid = result.valid
      formIsValid.value = valid
    }
    const errors = collectEditorFieldErrors()
    return valid && errors.length === 0
  }

  const cleanedData = computed<AlgorithmForm>(() => {
    return Object.fromEntries(
      Object.entries(data.value).filter(([, v]) => {
        if (Array.isArray(v) && v.length === 0) return false
        if (v === '') return false
        return true
      })
    )
  })

  const orgFromData = computed<Organisation | undefined>(() => {
    const authStore = useAuthStore()
    return authStore.organisations.find(
      (org) => org.name === data.value.organization
    )
  })

  async function fetchData(lars: string): Promise<void> {
    const schemaStore = useSchemaStore()
    const snackbarStore = useSnackbarStore()

    // We do not know which organisation the algorithm belongs to.
    data.value = {}
    loaded.value = false
    // Ask backend where to find the algoritmebeschrijving
    await getAlgorithmOwner(lars)
      .then(async (response) => {
        await getAlgorithm(response.data, lars)
          .then((response) => {
            data.value = response.data
          })
          .catch((error) => {
            if (error.status === 403) {
              snackbarStore.add(notifications.noAccessRights)
            } else {
              snackbarStore.add(notifications.unknownError)
            }
            router.push({ name: 'algorithm.index' })
          })
      })
      .catch((error) => {
        if (error.status === 404) {
          snackbarStore.add(notifications.cannotFindAlgorithmError)
        } else {
          snackbarStore.add(notifications.unknownError)
        }
        router.push({ name: 'algorithm.index' })
      })

    loaded.value = true
    // No duplicate loading if the schema in local cache is already good.
    if (
      data.value.standard_version &&
      schemaStore.loadedSchema !== data.value.standard_version
    ) {
      schemaStore.fetchSchema(data.value.standard_version)
    }
  }

  async function fetchAvailableActions(
    lars: string,
    algVersionId: string | undefined
  ) {
    if (!orgFromData.value) return noOrgSelectedResponse()
    await getAvailableActions(
      orgFromData.value.org_id,
      lars,
      algVersionId
    ).then((response) => {
      availableActions.value = response.data
    })
  }

  async function handleUpdate(
    lars: string
  ): Promise<UpdateAlgorithmResponse | NoOrgResponse> {
    const schemaStore = useSchemaStore()
    const snackbarStore = useSnackbarStore()

    if (!orgFromData.value) return noOrgSelectedResponse()
    saving.value = true
    return await updateAlgorithm(orgFromData.value, lars, cleanedData.value)
      .then(async (response) => {
        // check c3po changes
        if (response.data?.message !== 'NO_CHANGES') {
          unsavedChanges.value = false
          data.value.state = 'STATE_1'
          await fetchAvailableActions(
            lars,
            response.data?.alg_version_id
          ).catch(() => unknownError())
          snackbarStore.add(notifications.updateSuccess)
        } else {
          snackbarStore.add(notifications.updateNoChanges)
          unsavedChanges.value = false
        }
        return response
      })
      .catch((response) => {
        handleValidationError(
          response,
          snackbarStore,
          schemaStore,
          notifications.updateValidationError,
          notifications.updateGenericError
        )
        return response
      })
      .finally(() => {
        saving.value = false
      })
  }

  async function handleCreate(): Promise<
    CreateAlgorithmResponse | NoOrgResponse
  > {
    const authStore = useAuthStore()
    const schemaStore = useSchemaStore()
    const snackbarStore = useSnackbarStore()

    if (!orgFromData.value) return noOrgSelectedResponse()
    saving.value = true
    return await createAlgorithm(orgFromData.value, cleanedData.value)
      .then(async (response) => {
        data.value.lars = response.data.lars_code
        data.value.alg_version_id = response.data.alg_version_id
        unsavedChanges.value = false
        data.value.state = 'STATE_1'
        await fetchAvailableActions(
          response.data.lars_code,
          response.data?.alg_version_id
        ).catch(() => unknownError())
        // Change organisation based on the saved algorithm. Needed for loading from cookies
        authStore.selectOrganisation(orgFromData.value!.org_id)
        snackbarStore.add(notifications.createSuccess)
        return response
      })
      .catch((response) => {
        handleValidationError(
          response,
          snackbarStore,
          schemaStore,
          notifications.createValidationError,
          notifications.createGenericError
        )
        return response
      })
      .finally(() => {
        saving.value = false
      })
  }

  async function handleStateChange(
    lars: string,
    action: StateChangeAction,
    versionId?: string
  ) {
    const snackbarStore = useSnackbarStore()

    if (!orgFromData.value) return noOrgSelectedResponse()
    await updateAlgorithmState(
      orgFromData.value.org_id,
      lars,
      action,
      versionId
    )
      .then(async () => {
        await fetchAvailableActions(lars, versionId).catch(() => unknownError())
        data.value.state = action.target_state
        if (
          action.key === 'release_to_2' &&
          orgFromData.value?.flow === 'self_publish_two'
        ) {
          snackbarStore.add(notifications.releaseToReviewerSuccess)
        }
      })
      .catch(() => unknownError())
  }

  async function handleRemove(
    lars: string
  ): Promise<RemoveAlgorithmResponse | NoOrgResponse> {
    const snackbarStore = useSnackbarStore()

    if (!orgFromData.value) return noOrgSelectedResponse()
    return await removeAlgorithm(orgFromData.value, lars)
      .then((response) => {
        unsavedChanges.value = false
        snackbarStore.add(notifications.removeSuccess)
        return response
      })
      .catch((response) => {
        snackbarStore.add(notifications.removeError)
        return response
      })
  }

  async function handlePreview(lars: string): Promise<void | NoOrgResponse> {
    const snackbarStore = useSnackbarStore()

    if (!orgFromData.value) return noOrgSelectedResponse()
    previewLoading.value = true
    generatePreview(orgFromData.value, lars)
      .then((response) => {
        // open response.url in new tab
        window.open(response.data.url, '_blank')
      })
      .catch(() => {
        snackbarStore.add(notifications.previewError)
      })
      .finally(() => {
        previewLoading.value = false
      })
  }

  function pruneData(): void {
    const schemaStore = useSchemaStore()
    // Removes all data keys that do not appear in the current schema
    const formProperties = schemaStore.formProperties
    Object.keys(data.value).forEach((element) => {
      if (!(element in formProperties) && element !== 'lars') {
        delete data.value[element]
      }
    })
  }

  function handleSchemaSwap(oldVersion: string, newVersion: string): void {
    // Certain migrations need additional attention to detail
    if (oldVersion === '0.4' && newVersion === '1.0') {
      data.value.impacttoetsen = null
    }
  }

  return {
    data,
    availableActions,
    loaded,
    saving,
    previewLoading,
    unsavedChanges,
    formIsValid,
    editorFieldErrors,
    forceShowErrors,
    setValidator,
    setEditorFieldValidator,
    setComponentFieldError,
    collectEditorFieldErrors,
    runValidation,
    cleanedData,
    orgFromData,
    fetchData,
    fetchAvailableActions,
    handleUpdate,
    handleCreate,
    handleStateChange,
    handleRemove,
    handlePreview,
    pruneData,
    handleSchemaSwap,
  }
})
