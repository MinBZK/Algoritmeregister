<template>
  <div v-if="showBlock">
    <v-card elevation="0" border class="px-3 pt-1 pb-2 mb-3">
      <strong class="card-title">Acties</strong>
      <algreg-button
        v-if="
          selectableVersions.includes(dataStore.data.standard_version ?? '')
        "
        theme="purple"
        aria-haspopup="dialog"
        @confirm="layoutStore.showTemplateDrawer = true"
      >
        <v-icon size="16" aria-hidden="true">
          mdi-file-document-edit-outline
        </v-icon>
        Een sjabloon gebruiken
      </algreg-button>
      <algreg-button :disabled="!enablePreview" @confirm="handlePreview(lars)">
        <v-icon color="primary" size="16" aria-hidden="true">
          mdi-eye-outline
        </v-icon>
        Voorbeeld bekijken
        <span class="sr-only">(opent in nieuw tabblad)</span>
      </algreg-button>
    </v-card>
    <v-card elevation="0" border class="px-3 pt-1 pb-2 my-3">
      <strong class="card-title">Status</strong>
      <p class="card-title pt-2">Status publicatie</p>
      <div class="card-title">
        <status-chip />
      </div>
      <p class="card-title pt-2">Status van deze beschrijving</p>
      <div class="card-title">
        <template v-if="dataStore.unsavedChanges"> In bewerking </template>
        <template v-else-if="!lars"> Nieuw </template>
        <template v-else> Opgeslagen </template>
      </div>
      <p class="card-title pt-2 grey-darken-1">Laatst opgeslagen wijzigingen</p>
      <div v-if="formattedSavedDate" class="card-title grey-darken-1">
        {{ formattedSavedDate }}
      </div>
      <div v-else>
        <p class="card-title grey-darken-1">Nog niet opgeslagen!</p>
      </div>
      <algreg-button
        v-if="!!lars"
        class="mt-6"
        aria-haspopup="dialog"
        @confirm="layoutStore.showVersionDrawer = true"
      >
        <v-icon class="mr-1" color="primary" size="20" aria-hidden="true">
          mdi-history
        </v-icon>
        <span id="btn-title">Vorige versie ophalen</span>
      </algreg-button>
      <algreg-button
        theme="primary"
        :disabled="!enableSubmit"
        @confirm="handleSubmit(lars)"
      >
        <v-icon class="mr-1" size="20"> mdi-content-save </v-icon>
        <span id="btn-title"> Opslaan</span>
        <v-icon v-if="dataStore.saving" class="ml-3" size="25">
          mdi-loading mdi-spin
        </v-icon>
      </algreg-button>
    </v-card>
    <v-card
      v-if="!!lars && !!dataStore.orgFromData"
      elevation="0"
      border
      class="px-3 pt-1 pb-2 my-3"
    >
      <strong class="card-title">Vrijgeven en publiceren</strong>
      <template v-if="dataStore.availableActions.length > 0">
        <algreg-button
          v-for="action in dataStore.availableActions"
          :key="action.key"
          warn-with-dialog
          :disabled="!action.enabled || dataStore.unsavedChanges"
          :label="action.label"
          :dialog-title="dialogContent[action.key]?.title"
          :dialog-text="dialogContent[action.key]?.content"
          :theme="actionThemes[action.key]"
          @confirm="dataStore.handleStateChange(lars!, action, versionId)"
        />
      </template>
      <div v-else class="card-title">
        Acties worden zichtbaar na het opslaan.
      </div>
    </v-card>
    <v-card elevation="0" border class="px-3 pt-1 pb-2 my-3">
      <strong class="card-title"> Overige </strong>
      <download-dropdown
        :lars="lars"
        class="download-dropdown my-2"
        label="Download deze beschrijving"
      />
      <p class="card-title mt-4">Publicatie standaard</p>
      <v-select
        v-model="dataStore.data.standard_version"
        :items="selectableVersions"
        hide-details
        variant="outlined"
        rounded="lg"
        density="comfortable"
        class="v-col-12 px-0 py-1"
        @update:model-value="(e: string) => handleSchemaSwap(e)"
      />
    </v-card>
  </div>
</template>

<script setup lang="ts">
import AlgregButton from '@/components/AlgregButton.vue'
import DownloadDropdown from '@/components/features/algorithm/DownloadDropdown.vue'
import StatusChip from '@/components/FormSideBlock/StatusChip.vue'
import { useSchemaStore } from '@/store/schema'
import { useFormDataStore } from '@/store/form-data'
import { useSnackbarStore } from '@/store/snackbar'

import {
  dialogContent,
  actionThemes,
  notifications,
} from '@/config/notifications'
import publicationStandard from '@/config/publication-standard'
import router from '@/router'
import { useLayoutStore } from '@/store/layout'

const schemaStore = useSchemaStore()
const dataStore = useFormDataStore()
const snackbarStore = useSnackbarStore()
const layoutStore = useLayoutStore()

const props = defineProps<{
  lars?: string
  versionId?: string
}>()

const selectableVersions = ref(publicationStandard.availableVersions)

onMounted(() => {
  if (!props.lars) {
    dataStore.data.standard_version = publicationStandard.preferredVersion
  }
})

const showBlock = computed(() => schemaStore.loaded && dataStore.loaded)
const savedDate = computed(() => dataStore.data.create_dt)

const formattedSavedDate = computed<string | null>(() => {
  const d = savedDate.value
  if (!(d instanceof Date) || isNaN(d.getTime())) return null
  return (
    d.toLocaleDateString() +
    ', ' +
    d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  )
})

const handleSchemaSwap = async (version: string) => {
  const oldVersion = schemaStore.loadedSchema

  dataStore.loaded = false
  dataStore.unsavedChanges = true
  await schemaStore.fetchSchema(version)
  dataStore.handleSchemaSwap(oldVersion, version)
  dataStore.pruneData()
  dataStore.loaded = true
}

const enableSubmit = computed(
  () => dataStore.unsavedChanges && !dataStore.saving && dataStore.formIsValid
)
const handleSubmit = async (lars?: string) => {
  const valid = await dataStore.runValidation()
  if (!valid) {
    const errorTitles = dataStore.editorFieldErrors.map((e) => e.title)
    snackbarStore.add({
      ...notifications.frontendValidationError!,
      list: errorTitles.length > 0 ? errorTitles : undefined,
    })
    return { status: 0, data: null }
  }
  dataStore.data.name = dataStore.data?.name?.replace(/\r?\n|\r/g, '')
  if (lars) {
    const response = await dataStore.handleUpdate(lars)
    if (response.status === 200) {
      dataStore.data.create_dt = new Date()
      router.replace({
        name: 'algorithm.edit',
        params: { lars, algVersionId: response.data?.alg_version_id },
      })
    }
    return response
  } else {
    const response = await dataStore.handleCreate()
    // Backend POST returns 201 Created (not 200). Without this fix the
    // router.push below never fires, leaving the URL on /algoritme/aanmaken
    // — which keeps props.lars undefined and hides the "Vrijgeven en
    // publiceren" card until the user navigates away and edits the record.
    if (response.data && response.status === 201) {
      dataStore.data.create_dt = new Date()
      // Go to 'bewerken' page after creating and submitting a first version.
      router.push({
        name: 'algorithm.edit',
        params: {
          lars: response.data.lars_code,
          algVersionId: response.data.alg_version_id,
        },
      })
    }
    return response
  }
}

const enablePreview = true
const handlePreview = async (lars?: string) => {
  const response = await handleSubmit(lars)
  if (response.status === 200) {
    await dataStore.handlePreview(
      lars || (response.data as { lars_code: string }).lars_code
    )
  }
}
</script>

<style lang="scss">
:deep(.v-field__outline) {
  border-top-right-radius: 8px;
  border-bottom-right-radius: 8px;
}

.card-title {
  font-size: 15px;
}

.explainer-text {
  background-color: #f2f2f2;
  color: $primary;
  text-align: center;
  font-size: 0.8em;
  padding-bottom: 1em;
  padding-top: 0.5em;
  padding-left: 1.5em;
  padding-right: 1.5em;
  a {
    color: $primary;
  }
}

.download-dropdown {
  .download-button {
    border: 1px solid rgb(171, 171, 171) !important;
    border-left-width: 0px !important;
  }
}

.grey-darken-1 {
  color: #808080;
}
</style>
