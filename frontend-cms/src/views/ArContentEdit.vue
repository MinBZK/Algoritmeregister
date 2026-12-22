<template>
  <p v-if="loading">Bezig met laden…</p>

  <template v-else-if="field">
    <ArBreadcrumb :items="breadcrumbItems" />

    <div class="ar-pageheader">
      <div>
        <h1 tabindex="-1">{{ field.field_key }}</h1>
        <div class="ar-pageheader__meta">
          <span class="ar-path">{{ callKey }}</span>
          <button
            type="button"
            class="ar-iconbutton"
            aria-label="Aanroep kopiëren"
            title="Aanroep kopiëren"
            @click="copyCallKey"
          >
            <ArIcon name="copy" />
          </button>
          <ArStatus :variant="fieldStatus.variant" :label="fieldStatus.label" />
          <ArStatus
            variant="offline"
            :label="field.is_html ? 'Rijke tekst' : 'Platte tekst'"
          />
        </div>
      </div>
      <div class="ar-pageheader__actions">
        <router-link
          :to="{ name: 'ar-content' }"
          class="ar-button ar-button--ghost"
        >
          <ArIcon name="arrow-left" />
          Terug
        </router-link>
      </div>
    </div>

    <div class="ar-editor">
      <div>
        <div class="body-label-row">
          <span class="ar-field__label" id="ar-body-label">Tekst</span>
          <button
            v-if="field.is_html"
            type="button"
            class="ar-button ar-button--ghost ar-button--sm"
            @click="showDocumentPicker = true"
          >
            <ArIcon name="document" />
            Document invoegen
          </button>
        </div>
        <div class="ar-composer">
          <ArRichTextEditor
            v-if="field.is_html"
            ref="richText"
            v-model:content="form.body"
            labelled-by="ar-body-label"
            @update:content="editor.markDirty()"
          />
          <textarea
            v-else
            v-model="form.body"
            class="ar-composer__area plain-area"
            aria-labelledby="ar-body-label"
            rows="8"
            @input="editor.markDirty()"
          ></textarea>
        </div>
      </div>

      <aside aria-label="Publiceren">
        <div class="ar-panel">
          <p class="ar-panel__title">Status</p>
          <p class="panel-headline">{{ fieldStatus.label }}</p>
          <p class="panel-detail">{{ statusDetail }}</p>
          <output v-if="editor.unsavedChanges" class="ar-dirty">
            Niet-opgeslagen wijzigingen
          </output>
          <div class="ar-panel__actions">
            <button
              type="button"
              class="ar-button ar-button--primary ar-button--block"
              :aria-disabled="!canPublish || publishing || saving"
              :aria-describedby="canPublish ? undefined : 'ar-actions-hint'"
              @click="canPublish && !publishing && !saving && onPublishClick()"
            >
              Publiceren
            </button>
            <button
              type="button"
              class="ar-button ar-button--secondary ar-button--block"
              :class="{ 'is-loading': saving }"
              :aria-disabled="!canSave || saving"
              :aria-describedby="canSave ? undefined : 'ar-actions-hint'"
              @click="canSave && !saving && onSave()"
            >
              Concept opslaan
            </button>
          </div>
          <p
            v-if="actionsHint"
            id="ar-actions-hint"
            class="ar-field__hint panel-hint"
          >
            {{ actionsHint }}
          </p>
        </div>

        <div v-if="recentRevisions.length > 0" class="ar-panel">
          <p class="ar-panel__title">Recente versies</p>
          <ul class="ar-timeline">
            <li
              v-for="revision in recentRevisions"
              :key="revision.id"
              :class="{ 'is-current': revision.is_published }"
            >
              <p class="ar-timeline__label">
                Versie {{ revision.revision_number }}
                <template v-if="revision.is_published">— live</template>
              </p>
              <p class="ar-timeline__meta">
                {{ formatShortDate(revision.create_dt) }},
                {{ revision.edited_by || 'onbekend' }}
              </p>
            </li>
          </ul>
        </div>
      </aside>
    </div>

    <h2 class="revisions-heading">Revisies</h2>
    <p v-if="revisions.length === 0" class="ar-empty">Nog geen revisies.</p>
    <v-data-table
      v-else
      :headers="revisionHeaders"
      :items="revisions"
      :items-per-page="10"
      :items-per-page-options="[10, 50, 100]"
      :hide-default-footer="revisions.length <= 10"
    >
      <template #[`item.create_dt`]="{ item }">
        {{ formatDateTime(item.create_dt) }}
      </template>
      <template #[`item.is_published`]="{ item }">
        <ArStatus
          :variant="item.is_published ? 'live' : 'offline'"
          :label="item.is_published ? 'Live' : 'Concept'"
        />
      </template>
      <template #[`item.edited_by`]="{ item }">
        {{ item.edited_by || '—' }}
      </template>
      <template #[`item.actions`]="{ item }">
        <button
          type="button"
          class="ar-button ar-button--secondary ar-button--sm"
          :disabled="retrievingRevisionId === item.id"
          @click="retrieveRevision(item)"
        >
          Ophalen in concept
        </button>
      </template>
    </v-data-table>

    <algreg-warning-dialog
      v-model="showLeaveDialog"
      title="U heeft niet-opgeslagen wijzigingen."
      @confirmed="confirmNavigation"
    >
      Deze pagina verlaten of een andere versie ophalen overschrijft uw huidige,
      niet-opgeslagen tekst.
    </algreg-warning-dialog>

    <algreg-warning-dialog
      v-model="showPublishDialog"
      title="Publiceren is direct zichtbaar."
      @confirmed="onPublish"
    >
      Deze versie komt meteen op de publieke site te staan.
    </algreg-warning-dialog>

    <AkAssetPicker
      v-model="showDocumentPicker"
      kind="document"
      @pick="insertDocument"
    />
  </template>
</template>

<script setup lang="ts">
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import AkAssetPicker from '@/components/AkAssetPicker.vue'
import AlgregWarningDialog from '@/components/AlgregWarningDialog.vue'
import ArRichTextEditor from '@/components/ArRichTextEditor.vue'
import { documentLinkText } from '@/composables/useAkAssets'
import ArBreadcrumb, {
  type BreadcrumbItem,
} from '@/components/ui/ArBreadcrumb.vue'
import ArIcon from '@/components/ui/ArIcon.vue'
import ArStatus from '@/components/ui/ArStatus.vue'
import {
  getField,
  getRevision,
  getRevisions,
  publishRevision,
  saveRevision,
} from '@/services/ar-content'
import { useArEditorStore } from '@/store/ar-editor'
import { useSnackbarStore, SnackbarTheme } from '@/store/snackbar'
import { formatDateTime, formatShortDate } from '@/utils/formatDate'
import type { PublicationStatus } from '@/utils/publicationStatus'
import type {
  ArContentFieldForEditing,
  ArContentRevisionSummary,
} from '@/types/ar-content'
import type { AkAsset } from '@/types/ak'

const route = useRoute()
const snackbar = useSnackbarStore()
const editor = useArEditorStore()

const richText =
  useTemplateRef<InstanceType<typeof ArRichTextEditor>>('richText')
const showDocumentPicker = ref(false)

function insertDocument(asset: AkAsset) {
  richText.value?.insertLink(documentLinkText(asset), asset.url)
}

let fieldId = Number(route.params.fieldId)

const field = ref<ArContentFieldForEditing | null>(null)
const revisions = ref<ArContentRevisionSummary[]>([])
const loading = ref(true)
const saving = ref(false)
const publishing = ref(false)
const retrievingRevisionId = ref<number | null>(null)
const showLeaveDialog = ref(false)
const showPublishDialog = ref(false)
const publishTargetId = ref<number | null>(null)

const form = reactive({ body: '' })

const revisionHeaders = [
  { title: 'Versie', key: 'revision_number' },
  { title: 'Bewerkt door', key: 'edited_by' },
  { title: 'Datum', key: 'create_dt' },
  { title: 'Status', key: 'is_published' },
  { title: 'Actie', key: 'actions', sortable: false },
]

const callKey = computed(() =>
  field.value ? `p('${field.value.group_key}.${field.value.field_key}')` : ''
)

async function copyCallKey() {
  try {
    await navigator.clipboard.writeText(callKey.value)
    snackbar.add({
      message: 'Aanroep gekopieerd naar het klembord.',
      theme: SnackbarTheme.success,
    })
  } catch {
    snackbar.add({
      message: 'Kopiëren is mislukt. Selecteer de tekst handmatig.',
      theme: SnackbarTheme.error,
    })
  }
}

const latestNumber = computed(
  () => field.value?.latest_revision?.revision_number ?? 0
)
const latestRevisionId = computed(
  () => field.value?.latest_revision?.id ?? null
)
const hasNewerDraft = computed(
  () =>
    field.value !== null &&
    field.value.latest_revision !== null &&
    field.value.latest_revision.id !== field.value.published_revision_id
)

const canSave = computed(() => editor.unsavedChanges)
const canPublish = computed(
  () =>
    latestRevisionId.value !== null &&
    (editor.unsavedChanges || hasNewerDraft.value)
)
const actionsHint = computed(() => {
  if (canSave.value) return ''
  return canPublish.value
    ? 'Het opgeslagen concept staat klaar om te publiceren; er zijn geen nieuwe wijzigingen om op te slaan.'
    : 'Geen wijzigingen om op te slaan of te publiceren. Pas de tekst aan of haal een oudere versie op onder Revisies.'
})

function errorMessage(error: unknown, fallback: string): string {
  return typeof error === 'object' && error !== null && 'data' in error
    ? String(error.data)
    : fallback
}

const breadcrumbItems = computed<BreadcrumbItem[]>(() => [
  { label: "Algoritmeregister-pagina's", to: { name: 'ar-content' } },
  { label: field.value?.group_key ?? '' },
  { label: field.value?.field_key ?? '' },
])

const fieldStatus = computed<PublicationStatus>(() => {
  const current = field.value
  if (!current?.published_revision_id) {
    return { variant: 'offline', label: 'Nooit gepubliceerd' }
  }
  if (hasNewerDraft.value) {
    return {
      variant: 'draft',
      label: `Concept (versie ${latestNumber.value}) staat klaar; versie ${current.published_revision_number} is live`,
    }
  }
  return {
    variant: 'live',
    label: `Versie ${current.published_revision_number} is live`,
  }
})

const statusDetail = computed(() => {
  if (!field.value?.published_revision_id) {
    return 'Nog niet zichtbaar voor bezoekers.'
  }
  return hasNewerDraft.value
    ? 'Er staan opgeslagen wijzigingen klaar die nog niet live zijn.'
    : 'Geen openstaande wijzigingen.'
})

// list_revisions() returns newest first.
const recentRevisions = computed(() => revisions.value.slice(0, 3))

async function load() {
  const [fieldResponse, revisionsResponse] = await Promise.all([
    getField(fieldId),
    getRevisions(fieldId),
  ])
  field.value = fieldResponse.data
  revisions.value = revisionsResponse.data
  form.body = field.value.latest_revision?.body ?? ''
  editor.markClean()
}

async function onSave(): Promise<boolean> {
  if (!field.value) return false
  saving.value = true
  try {
    await saveRevision(fieldId, {
      body: form.body,
      base_revision_number: latestNumber.value,
    })
    await load()
    snackbar.add({
      message:
        'Concept opgeslagen. De bezoeker ziet nog de gepubliceerde versie.',
      theme: SnackbarTheme.success,
    })
    return true
  } catch (error: unknown) {
    const status = (error as { status?: number })?.status
    snackbar.add({
      message:
        status === 409
          ? 'Iemand anders heeft dit veld intussen opgeslagen. Uw tekst staat er nog; ' +
            'open het veld opnieuw in een tweede tabblad om de versies te vergelijken.'
          : errorMessage(error, 'Opslaan is mislukt.'),
      theme: SnackbarTheme.error,
    })
    return false
  } finally {
    saving.value = false
  }
}

async function onPublishClick() {
  if (!field.value) return
  if (editor.unsavedChanges) {
    const saved = await onSave()
    if (!saved) return
  }
  if (!latestRevisionId.value) return
  askPublish(latestRevisionId.value)
}

function askPublish(revisionId: number) {
  publishTargetId.value = revisionId
  showPublishDialog.value = true
}

async function onPublish() {
  if (publishTargetId.value === null) return
  publishing.value = true
  try {
    await publishRevision(fieldId, publishTargetId.value)
    await load()
    snackbar.add({
      message: 'Gepubliceerd. Deze versie staat nu op de publieke site.',
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Publiceren is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    publishTargetId.value = null
    publishing.value = false
  }
}

/**
 * Load a past revision's content as an unsaved concept -- does not publish
 * or save anything by itself. Mirrors AkPageEdit.vue's "Ophalen in
 * concept" flow.
 */
async function retrieveRevision(revision: ArContentRevisionSummary) {
  const proceed = await confirmDiscardIfDirty()
  if (!proceed) return

  retrievingRevisionId.value = revision.id
  try {
    const response = await getRevision(fieldId, revision.id)
    const unchanged = response.data.body === form.body
    form.body = response.data.body
    if (unchanged) {
      snackbar.add({
        message: `Versie ${revision.revision_number} is al de tekst die nu in het veld staat.`,
        theme: SnackbarTheme.success,
      })
    } else {
      editor.markDirty()
      snackbar.add({
        message: `Versie ${revision.revision_number} opgehaald als concept. Nog niet opgeslagen of gepubliceerd.`,
        theme: SnackbarTheme.success,
      })
    }
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Ophalen van deze versie is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    retrievingRevisionId.value = null
  }
}

let pendingNavigationResolve: ((value: boolean) => void) | null = null

const confirmNavigation = () => {
  if (pendingNavigationResolve) {
    pendingNavigationResolve(true)
    pendingNavigationResolve = null
    editor.markClean()
  }
}

function confirmDiscardIfDirty(): Promise<boolean> | boolean {
  if (!editor.unsavedChanges) return true
  return new Promise<boolean>((resolve) => {
    pendingNavigationResolve = resolve
    showLeaveDialog.value = true
    const unwatch = watch(showLeaveDialog, (isOpen) => {
      if (!isOpen && pendingNavigationResolve) {
        resolve(false)
        pendingNavigationResolve = null
        unwatch()
      }
    })
  })
}

onBeforeRouteLeave(() => confirmDiscardIfDirty())

onBeforeRouteUpdate(async (to) => {
  const proceed = await confirmDiscardIfDirty()
  if (!proceed) return false

  fieldId = Number(to.params.fieldId)
  loading.value = true
  try {
    await load()
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Het veld kon niet worden geladen.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    loading.value = false
  }
  return true
})

const handleBeforeUnload = (event: BeforeUnloadEvent) => {
  event.preventDefault()
  event.returnValue = ''
}

watch(
  () => editor.unsavedChanges,
  (dirty) => {
    if (dirty) {
      window.addEventListener('beforeunload', handleBeforeUnload, {
        capture: true,
      })
    } else {
      window.removeEventListener('beforeunload', handleBeforeUnload, {
        capture: true,
      })
    }
  }
)

onUnmounted(() => {
  window.removeEventListener('beforeunload', handleBeforeUnload, {
    capture: true,
  })
  editor.markClean()
})

onMounted(async () => {
  try {
    await load()
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Het veld kon niet worden geladen.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.body-label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--ar-space-2);
}

.panel-hint {
  margin: var(--ar-space-2) 0 0;
}

.panel-headline {
  font-weight: var(--ar-weight-medium);
}

.panel-detail {
  font-size: var(--ar-size-13);
  color: var(--ar-text-muted);
}

.plain-area {
  min-height: 12rem;
  font-family: var(--ar-font-ui);
  font-size: var(--ar-size-15);
}

.revisions-heading {
  margin: var(--ar-space-8) 0 var(--ar-space-3);
}

.ar-pageheader__actions .ar-button {
  text-decoration: none;
}
</style>
