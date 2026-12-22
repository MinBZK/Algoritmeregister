<template>
  <v-row>
    <v-col cols="9">
      <div
        v-if="!schemaStore.loaded || !dataStore.loaded"
        role="status"
        aria-label="Formulier wordt geladen, een moment geduld."
      >
        <v-progress-circular
          indeterminate
          :size="64"
          :width="6"
          aria-hidden="true"
        />
      </div>

      <v-card
        v-if="schemaStore.loaded && dataStore.loaded"
        flat
        border
        class="pa-2"
      >
        <div
          v-if="dataStore.editorFieldErrors.length"
          ref="errorSummaryRef"
          tabindex="-1"
          role="group"
          aria-labelledby="error-summary-heading"
          class="error-summary ma-4"
        >
          <p id="error-summary-heading" class="error-summary__title">
            {{
              dataStore.editorFieldErrors.length === 1
                ? 'Er is 1 fout gevonden:'
                : `Er zijn ${dataStore.editorFieldErrors.length} fouten gevonden:`
            }}
          </p>
          <ul class="error-summary__list">
            <li v-for="error in dataStore.editorFieldErrors" :key="error.key">
              <a
                :href="`#field-label-${error.key}`"
                @click.prevent="scrollToField(error.key)"
              >
                {{ error.title }}: {{ error.message }}
              </a>
            </li>
          </ul>
        </div>
        <quality-inspector class="ma-4" />
        <v-card-text>
          <v-form
            ref="form"
            v-model="dataStore.formIsValid"
            aria-label="Algoritmebeschrijving formulier"
          >
            <form-field-wrapper
              v-for="(
                fieldProperties, key, index
              ) in schemaStore.formProperties"
              :key="key"
              :field-properties="fieldProperties"
              :field-key="key as string"
              :rule-set="key as string"
              :field-index="index + 1"
              :field-total="Object.keys(schemaStore.formProperties).length"
              class="form-field"
            />
          </v-form>
        </v-card-text>
      </v-card>
    </v-col>
    <v-col cols="3" class="sticky">
      <form-side-block :lars="props.lars" :version-id="props.algVersionId" />
    </v-col>
  </v-row>
  <algreg-warning-dialog
    v-model="showUnsavedChangesDialog"
    title="Niet-opgeslagen wijzigingen"
    @confirmed="confirmNavigation"
  >
    Wijzigingen die je hebt aangebracht, worden mogelijk niet opgeslagen.
  </algreg-warning-dialog>
</template>

<script setup lang="ts">
import { useSchemaStore } from '@/store/schema'
import { useFormDataStore, type EditorFieldError } from '@/store/form-data'
import FormFieldWrapper from '@/components/FormFieldWrapper.vue'
import FormSideBlock from '@/components/FormSideBlock/FormSideBlock.vue'
import AlgregWarningDialog from '@/components/AlgregWarningDialog.vue'
import publicationStandard from '@/config/publication-standard'

import QualityInspector from '@/components/features/algorithm/QualityInspector/index.vue'
import { useArchiveStore } from '@/store/archive'
import { AlgorithmForm } from '@/types/algorithm'

const props = defineProps<{
  lars?: string
  algVersionId?: string
}>()

const schemaStore = useSchemaStore()
const dataStore = useFormDataStore()
const archiveStore = useArchiveStore()
dataStore.unsavedChanges = false

onMounted(async () => {
  if (props.lars) {
    await dataStore.fetchData(props.lars)
    const selectedArchiveVersion = archiveStore.selectedVersion
    if (selectedArchiveVersion) {
      dataStore.data = selectedArchiveVersion as AlgorithmForm
      dataStore.data.state = 'STATE_1'
      dataStore.unsavedChanges = true
    }
    await dataStore.fetchAvailableActions(props.lars, props.algVersionId!)
  } else {
    dataStore.data = {}
    dataStore.loaded = true
    await schemaStore.fetchSchema(publicationStandard.preferredVersion)
  }
})

const form = ref<{ validate: () => Promise<{ valid: boolean }> } | null>(null)
const errorSummaryRef = ref<HTMLElement | null>(null)

function scrollToField(key: string) {
  document.getElementById(`field-label-${key}`)?.scrollIntoView({
    behavior: 'smooth',
    block: 'center',
  })
}

watch(form, () => {
  if (form.value) {
    dataStore.setValidator(() => form.value.validate())
    dataStore.setEditorFieldValidator(() => {
      const errors: EditorFieldError[] = []
      for (const [key, field] of Object.entries(schemaStore.formProperties)) {
        if (field.type === 'fixed') continue
        const rules = field.rules ?? []
        for (const rule of rules) {
          const result = rule(
            dataStore.data[key as keyof typeof dataStore.data]
          )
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
    })
  }
})

watch(
  () => dataStore.editorFieldErrors.length,
  (count) => {
    if (count > 0) nextTick(() => errorSummaryRef.value?.focus())
  }
)

// Move focus to the first form field when form finishes loading (create AND edit mode)
watch(
  () => dataStore.loaded && schemaStore.loaded,
  (loaded) => {
    if (!loaded) return
    nextTick(() => {
      const firstField = document.querySelector<HTMLElement>(
        '.form-field-wrapper textarea, .form-field-wrapper .ql-editor, .form-field-wrapper input'
      )
      firstField?.focus()
    })
  }
)

const showUnsavedChangesDialog = ref(false)
let pendingNavigationResolve: ((value: boolean) => void) | null = null

const confirmNavigation = () => {
  if (pendingNavigationResolve) {
    pendingNavigationResolve(true)
    pendingNavigationResolve = null
  }
}

// Checks routing within website
onBeforeRouteLeave(() => {
  archiveStore.selectedVersion = null
  if (!dataStore.unsavedChanges) return true
  return new Promise<boolean>((resolve) => {
    pendingNavigationResolve = resolve
    showUnsavedChangesDialog.value = true
    const unwatch = watch(showUnsavedChangesDialog, (isOpen) => {
      if (!isOpen && pendingNavigationResolve) {
        resolve(false)
        pendingNavigationResolve = null
        unwatch()
      }
    })
  })
})

// Checks other routing (exit browser, back/forward)
const handleBeforeUnload = (event: BeforeUnloadEvent) => {
  event.preventDefault()
  event.returnValue = ''
}

const changeWatcher = computed(() => dataStore.unsavedChanges)
watch(changeWatcher, () => {
  if (dataStore.unsavedChanges) {
    window.addEventListener('beforeunload', handleBeforeUnload, {
      capture: true,
    })
  } else {
    window.removeEventListener('beforeunload', handleBeforeUnload, {
      capture: true,
    })
  }
})
</script>

<style scoped lang="scss">
:deep(.v-progress-circular) {
  display: block;
  margin: 5em auto;
}

.floating-alert {
  position: sticky;
  position: -webkit-sticky; /* Safari */
  z-index: 1;
  left: 50%;
  top: 10px;
}

.form-field {
  padding: 0 0 0 0;
}

.error-summary {
  border: 2px solid rgb(var(--v-theme-error));
  border-radius: 8px;
  padding: 1em;

  &__title {
    font-weight: bold;
    color: rgb(var(--v-theme-error));
    margin-bottom: 0.5em;
  }

  &__list {
    padding-left: 1.5em;
    a {
      color: rgb(var(--v-theme-error));
    }
  }
}

.margin-bottom-1 {
  margin-bottom: 1em;
}

:deep(.v-card) {
  border-radius: 16px;
  box-shadow: 0px 0px 8px 0px #f3f4f6 !important;
}
</style>
