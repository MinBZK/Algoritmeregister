<template>
  <ArBreadcrumb v-if="fromAkPage" :items="breadcrumbItems" />

  <div class="ar-pageheader">
    <div>
      <h1 tabindex="-1">Media</h1>
      <p class="ar-pageheader__lead">
        Afbeeldingen en pdf's voor Algoritmekader-pagina's en AR-teksten.
        Alt-tekst is verplicht, tenzij een afbeelding puur decoratief is. Een
        pdf moet toegankelijk zijn: getagd, met titel, taal en alt-teksten.
      </p>
    </div>
    <div v-if="fromAkPage" class="ar-pageheader__actions">
      <router-link :to="backTarget" class="ar-button ar-button--ghost">
        <ArIcon name="arrow-left" />
        Terug naar de pagina
      </router-link>
    </div>
  </div>

  <!-- Upload -->
  <section class="ar-panel" aria-labelledby="upload-title">
    <h2 id="upload-title" class="ar-panel__title">
      Afbeelding of pdf uploaden
    </h2>
    <div class="ar-upload">
      <ArFileDropzone
        v-model="file"
        :accept="acceptAttribute"
        prompt="Sleep een afbeelding of pdf hierheen"
        :max-bytes="constraints?.max_bytes"
        :error="fileError"
      />

      <AkPdfUploadForm
        v-if="uploadIsPdf"
        ref="pdfForm"
        v-model:file="file"
        embedded
        existing-label="Toon de bestaande"
        @uploaded="onPdfUploaded"
        @existing="showExisting"
      />
      <div v-else>
        <div class="ar-field">
          <label class="ar-field__label" for="upload-alt">Alt-tekst</label>
          <textarea
            id="upload-alt"
            v-model="uploadAltText"
            class="ar-input"
            rows="4"
            :disabled="uploadIsDecorative"
            placeholder="Beschrijf wat er te zien is, voor wie de afbeelding niet kan zien."
            aria-describedby="upload-alt-hint"
          ></textarea>
          <p id="upload-alt-hint" class="ar-field__hint">{{ altTextHint }}</p>
        </div>
        <label class="ar-check">
          <input v-model="uploadIsDecorative" type="checkbox" />
          Decoratief — deze afbeelding voegt geen informatie toe
        </label>
      </div>
    </div>

    <div class="ar-upload__foot">
      <button
        type="button"
        class="ar-button ar-button--primary"
        :class="{ 'is-loading': uploadBusy }"
        :disabled="!uploadReady || uploadBusy"
        @click="submitUpload"
      >
        <ArIcon name="upload" />
        Uploaden
      </button>
      <p v-if="!uploadReady && file && !fileError" class="ar-field__hint">
        <template v-if="uploadIsPdf">
          Bevestig dat je de pdf hebt gecontroleerd.
        </template>
        <template v-else>
          Vul een alt-tekst in of markeer de afbeelding als decoratief.
        </template>
      </p>
    </div>
  </section>

  <!-- Library -->
  <div class="ar-librarybar">
    <h2>Mediabibliotheek</h2>
    <ArStatus
      v-if="attentionCount > 0"
      variant="draft"
      :label="`${attentionCount} zonder bruikbare alt-tekst`"
    />
    <div class="ar-search library-search">
      <ArIcon name="search" />
      <label class="ar-visually-hidden" for="media-search">
        Zoek op bestandsnaam
      </label>
      <input
        id="media-search"
        v-model="search"
        class="ar-input"
        type="search"
        placeholder="Zoek op bestandsnaam"
      />
    </div>
    <label class="ar-switch library-filter">
      <input v-model="onlyNeedsAttention" type="checkbox" @change="load" />
      <span class="ar-switch__track" aria-hidden="true"></span>
      Alleen afbeeldingen die opvolging vragen
    </label>
  </div>

  <p v-if="loading" class="ar-field__hint">Laden…</p>
  <p v-else-if="visibleAssets.length === 0" class="ar-empty">
    <template v-if="search">
      Geen afbeeldingen gevonden voor "{{ search }}".
    </template>
    <template v-else-if="onlyNeedsAttention">
      Geen enkele afbeelding vraagt nog om opvolging.
    </template>
    <template v-else>
      Er staan nog geen afbeeldingen in de mediabibliotheek.
    </template>
  </p>

  <ul v-else class="ar-medialist media-list">
    <li v-for="asset in visibleAssets" :key="asset.id" class="ar-media">
      <div class="ar-media__thumb">
        <ArIcon v-if="isDocument(asset)" name="document" class="doc-icon" />
        <img v-else :src="asset.url" :alt="asset.alt_text ?? ''" />
      </div>

      <div>
        <div class="ar-media__head">
          <h3 class="ar-media__name">{{ asset.filename }}</h3>
          <ArStatus
            v-if="attentionReason(asset)"
            variant="draft"
            label="Opvolging nodig"
          />
          <ArStatus
            v-else-if="isDocument(asset)"
            variant="live"
            label="Toegankelijkheid gecontroleerd"
          />
          <ArStatus
            v-else
            variant="live"
            :label="asset.is_decorative ? 'Decoratief' : 'Alt-tekst aanwezig'"
          />
          <span class="ar-media__meta">
            {{ asset.mime_type }} · {{ formatDimensions(asset) }} ·
            {{ formatBytes(asset.byte_size) }}
            <template v-if="asset.replaced_dt">
              · vervangen {{ formatShortDate(asset.replaced_dt) }}
            </template>
          </span>
        </div>
        <p v-if="asset.source_url" class="ar-media__meta source">
          Gemigreerd van {{ asset.source_url }}
        </p>

        <div v-if="isDocument(asset)" class="ar-media__body">
          <label class="ar-field__label" :for="`title-${asset.id}`">
            Titel (wordt de linktekst)
          </label>
          <input
            :id="`title-${asset.id}`"
            v-model="drafts[asset.id].title"
            class="ar-input"
            type="text"
            :aria-describedby="`title-hint-${asset.id}`"
          />
          <p :id="`title-hint-${asset.id}`" class="ar-field__hint">
            Gecontroleerd door {{ asset.a11y_confirmed_by ?? 'onbekend' }}.
            <template v-if="usages[asset.id]?.length">
              Gebruikt in:
              {{
                usages[asset.id].map((usage) => usageLabel(usage)).join(', ')
              }}.
            </template>
            <template v-else-if="usages[asset.id]">
              Nog nergens gebruikt.
            </template>
          </p>
        </div>

        <div v-else class="ar-media__body">
          <label class="ar-field__label" :for="`alt-${asset.id}`">
            Alt-tekst
          </label>
          <textarea
            :id="`alt-${asset.id}`"
            v-model="drafts[asset.id].alt_text"
            class="ar-input"
            rows="2"
            :disabled="drafts[asset.id].is_decorative"
            :aria-describedby="
              attentionReason(asset) ? `alt-reason-${asset.id}` : undefined
            "
          ></textarea>
          <p
            v-if="attentionReason(asset)"
            :id="`alt-reason-${asset.id}`"
            class="ar-field__hint"
          >
            {{ attentionReason(asset) }}
          </p>
        </div>

        <div class="ar-media__foot">
          <label v-if="!isDocument(asset)" class="ar-check">
            <input v-model="drafts[asset.id].is_decorative" type="checkbox" />
            Decoratief
          </label>
          <span class="ar-media__spacer"></span>
          <button
            type="button"
            class="ar-button ar-button--secondary ar-button--sm"
            :class="{ 'is-loading': savingId === asset.id }"
            :disabled="!isDirty(asset) || savingId === asset.id"
            @click="onSave(asset)"
          >
            Opslaan
          </button>
          <button
            v-if="isDocument(asset)"
            type="button"
            class="ar-button ar-button--secondary ar-button--sm"
            @click="assetToReplace = asset"
          >
            <ArIcon name="upload" />
            Vervangen
          </button>
          <button
            v-if="isDocument(asset)"
            type="button"
            class="ar-button ar-button--ghost ar-button--sm"
            @click="copyText(asset.url, 'Link gekopieerd.')"
          >
            <ArIcon name="copy" />
            Link kopiëren
          </button>
          <button
            type="button"
            class="ar-button ar-button--ghost ar-button--sm"
            @click="copyText(markdownForAsset(asset), 'Markdown gekopieerd.')"
          >
            <ArIcon name="copy" />
            Markdown kopiëren
          </button>
          <button
            type="button"
            class="ar-button ar-button--danger ar-button--sm"
            @click="askDelete(asset)"
          >
            <ArIcon name="trash" />
            Verwijderen
          </button>
        </div>
      </div>
    </li>
  </ul>

  <algreg-warning-dialog
    v-model="deleteDialog"
    title="Verwijderen kan niet ongedaan worden gemaakt."
    @confirmed="onDelete"
  >
    <template v-if="assetToDelete">
      <p>
        &ldquo;{{ assetToDelete.filename }}&rdquo; wordt uit de mediabibliotheek
        <em>en</em> uit de mediaopslag verwijderd.
      </p>
      <template v-if="deleteUsage === null">
        <p>Bezig met nakijken waar het bestand gebruikt wordt…</p>
      </template>
      <template v-else-if="deleteUsage.length > 0">
        <p>
          <strong>Dit bestand wordt nog gebruikt.</strong> Daar staat na het
          verwijderen een gebroken
          {{ isDocument(assetToDelete) ? 'link' : 'afbeelding' }}:
        </p>
        <ul>
          <li v-for="usage in deleteUsage" :key="`${usage.kind}-${usage.id}`">
            {{ usageLabel(usage) }}
          </li>
        </ul>
      </template>
      <p v-else>Het bestand wordt nergens gebruikt.</p>
    </template>
  </algreg-warning-dialog>

  <v-dialog
    :model-value="assetToReplace !== null"
    max-width="720"
    scrollable
    @update:model-value="
      (isOpen: boolean) => !isOpen && (assetToReplace = null)
    "
  >
    <v-card v-if="assetToReplace">
      <v-card-title>Pdf vervangen</v-card-title>
      <v-card-text>
        <p class="replace-intro">
          De nieuwe versie komt onder hetzelfde adres te staan als &ldquo;{{
            assetToReplace.title || assetToReplace.filename
          }}&rdquo;.
          <template v-if="usages[assetToReplace.id]?.length">
            Deze plekken tonen daarna automatisch de nieuwe versie, zonder dat
            je de tekst hoeft aan te passen:
          </template>
          <template v-else-if="usages[assetToReplace.id]">
            De pdf wordt nog nergens gebruikt.
          </template>
        </p>
        <ul v-if="usages[assetToReplace.id]?.length" class="replace-usage">
          <li
            v-for="usage in usages[assetToReplace.id]"
            :key="`${usage.kind}-${usage.id}`"
          >
            {{ usageLabel(usage) }}
          </li>
        </ul>
        <p class="ar-field__hint replace-intro">
          De linktekst in die teksten verandert niet mee. Geef je een nieuwe
          titel, controleer dan of de linkteksten nog kloppen. Bezoekers zien de
          nieuwe versie binnen ongeveer 5 minuten.
        </p>
        <AkPdfUploadForm
          :replace-asset="assetToReplace"
          @uploaded="onReplaced"
          @cancel="assetToReplace = null"
        />
      </v-card-text>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
import AkPdfUploadForm from '@/components/AkPdfUploadForm.vue'
import AlgregWarningDialog from '@/components/AlgregWarningDialog.vue'
import ArFileDropzone from '@/components/ui/ArFileDropzone.vue'
import ArBreadcrumb, {
  type BreadcrumbItem,
} from '@/components/ui/ArBreadcrumb.vue'
import ArIcon from '@/components/ui/ArIcon.vue'
import ArStatus from '@/components/ui/ArStatus.vue'
import {
  deleteAsset,
  getAssetConstraints,
  getAssets,
  getAssetUsage,
  updateAsset,
  uploadAsset,
} from '@/services/ak-assets'
import {
  attentionReason,
  formatBytes,
  formatDimensions,
  isDocument,
  isPdfFile,
  markdownForAsset,
  requestErrorMessage,
  validateFile,
} from '@/composables/useAkAssets'
import { useSnackbarStore, SnackbarTheme } from '@/store/snackbar'
import { mediaSummary, useWorkspaceStore } from '@/store/workspace'
import { formatShortDate } from '@/utils/formatDate'
import type {
  AkAsset,
  AkAssetConstraints,
  AkAssetUpdatable,
  AkAssetUsage,
} from '@/types/ak'

const snackbar = useSnackbarStore()
const workspaceStore = useWorkspaceStore()
const route = useRoute()

// "Media beheren" in AkPageEdit.vue opens this view in a new tab and passes
// the originating page along as a query param, since a new tab has no
// browser history to fall back on.
const fromAkPage = computed(() => {
  const { from, fromId, fromTitle } = route.query
  return from === 'ak-page-edit' && typeof fromId === 'string'
    ? { id: fromId, title: typeof fromTitle === 'string' ? fromTitle : fromId }
    : null
})

const backTarget = computed(() =>
  fromAkPage.value
    ? { name: 'ak-page-edit', params: { pageId: fromAkPage.value.id } }
    : { name: 'ak-pages' }
)

const breadcrumbItems = computed<BreadcrumbItem[]>(() => [
  { label: "Algoritmekader-pagina's", to: { name: 'ak-pages' } },
  ...(fromAkPage.value
    ? [{ label: fromAkPage.value.title, to: backTarget.value }]
    : []),
  { label: 'Media' },
])

const assets = ref<AkAsset[]>([])
const constraints = ref<AkAssetConstraints | null>(null)
const loading = ref(false)
const onlyNeedsAttention = ref(false)
const search = ref('')

const visibleAssets = computed(() => {
  const needle = search.value.trim().toLowerCase()
  if (!needle) return assets.value
  return assets.value.filter(
    (asset) =>
      asset.filename.toLowerCase().includes(needle) ||
      (asset.title ?? '').toLowerCase().includes(needle)
  )
})

const usages = ref<Record<number, AkAssetUsage[]>>({})
const deleteUsage = ref<AkAssetUsage[] | null>(null)

function usageLabel(usage: AkAssetUsage): string {
  const where = usage.kind === 'ar' ? 'AR-tekst' : 'AK-pagina'
  return `${where} ${usage.label}${usage.published ? '' : ' (concept)'}`
}

const attentionCount = computed(
  () => assets.value.filter((asset) => attentionReason(asset) !== null).length
)

// Per-asset edit buffers, keyed by id. Editing in place on `assets` would make
// "has this changed?" impossible to answer, which is what drives the Opslaan
// button's disabled state.
const drafts = ref<Record<number, AkAssetUpdatable>>({})
const savingId = ref<number | null>(null)

const file = ref<File | null>(null)
const uploadAltText = ref('')
const uploadIsDecorative = ref(false)
const assetToReplace = ref<AkAsset | null>(null)
const uploading = ref(false)

const uploadIsPdf = computed(() => file.value !== null && isPdfFile(file.value))

const deleteDialog = ref(false)
const assetToDelete = ref<AkAsset | null>(null)

const acceptAttribute = computed(() =>
  constraints.value
    ? constraints.value.allowed_mime_types.join(',')
    : 'image/*,application/pdf'
)

const fileError = computed(() =>
  file.value ? validateFile(file.value, constraints.value) : null
)

const altTextHint = computed(() =>
  uploadIsDecorative.value
    ? 'Niet nodig: de afbeelding is als decoratief gemarkeerd.'
    : 'Noem wat er te zien is en waarom het er staat. Begin niet met "afbeelding van".'
)

const canUpload = computed(
  () =>
    file.value !== null &&
    fileError.value === null &&
    (uploadIsDecorative.value || uploadAltText.value.trim().length > 0)
)

const pdfForm = useTemplateRef<InstanceType<typeof AkPdfUploadForm>>('pdfForm')
const uploadReady = computed(() =>
  uploadIsPdf.value ? (pdfForm.value?.canUpload ?? false) : canUpload.value
)
const uploadBusy = computed(() =>
  uploadIsPdf.value ? (pdfForm.value?.uploading ?? false) : uploading.value
)

function submitUpload() {
  if (uploadIsPdf.value) pdfForm.value?.upload()
  else onUpload()
}

onMounted(async () => {
  await Promise.all([loadConstraints(), load()])
})

async function loadConstraints() {
  try {
    const response = await getAssetConstraints()
    constraints.value = response.data
  } catch {
    // Non-fatal: validateFile() falls back to letting the backend decide.
    constraints.value = null
  }
}

async function load() {
  loading.value = true
  try {
    const response = await getAssets(onlyNeedsAttention.value)
    assets.value = response.data
    // Only the unfiltered list says how many images there are in total.
    if (!onlyNeedsAttention.value) {
      workspaceStore.report(
        'media',
        mediaSummary(response.data.length, attentionCount.value)
      )
    }
    drafts.value = Object.fromEntries(
      response.data.map((asset) => [asset.id, draftFor(asset)])
    )
    await loadDocumentUsages(response.data)
  } catch (error: unknown) {
    snackbar.add({ message: errorMessage(error), theme: SnackbarTheme.error })
  } finally {
    loading.value = false
  }
}

function draftFor(asset: AkAsset): AkAssetUpdatable {
  return {
    alt_text: asset.alt_text,
    is_decorative: asset.is_decorative,
    title: asset.title,
  }
}

async function loadDocumentUsages(list: AkAsset[]) {
  const documents = list.filter((asset) => isDocument(asset))
  const results = await Promise.allSettled(
    documents.map((asset) => getAssetUsage(asset.id))
  )
  const found: Record<number, AkAssetUsage[]> = {}
  results.forEach((result, index) => {
    if (result.status === 'fulfilled') {
      found[documents[index].id] = result.value.data
    }
  })
  usages.value = found
}

function isDirty(asset: AkAsset): boolean {
  const draft = drafts.value[asset.id]
  if (!draft) return false
  if (isDocument(asset)) {
    return (draft.title ?? '').trim() !== (asset.title ?? '')
  }
  return (
    (draft.alt_text ?? '') !== (asset.alt_text ?? '') ||
    draft.is_decorative !== asset.is_decorative
  )
}

async function onSave(asset: AkAsset) {
  const draft = drafts.value[asset.id]
  const document = isDocument(asset)
  savingId.value = asset.id
  try {
    const response = await updateAsset(
      asset.id,
      document
        ? {
            alt_text: null,
            is_decorative: false,
            title: draft.title?.trim() || null,
          }
        : {
            // Empty means "no alt text", which is a different thing from "" to
            // the backend's is-it-missing check.
            alt_text: draft.is_decorative
              ? null
              : draft.alt_text?.trim() || null,
            is_decorative: draft.is_decorative,
          }
    )
    replaceAsset(response.data)
    snackbar.add({
      message: document ? 'Titel opgeslagen.' : 'Alt-tekst opgeslagen.',
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    snackbar.add({ message: errorMessage(error), theme: SnackbarTheme.error })
  } finally {
    savingId.value = null
  }
}

function replaceAsset(updated: AkAsset) {
  // With the follow-up filter on, a saved asset no longer belongs in the list
  // -- dropping it is the visible confirmation that it is done.
  if (onlyNeedsAttention.value) {
    assets.value = assets.value.filter((asset) => asset.id !== updated.id)
    delete drafts.value[updated.id]
    return
  }
  assets.value = assets.value.map((asset) =>
    asset.id === updated.id ? updated : asset
  )
  drafts.value[updated.id] = draftFor(updated)
}

async function onUpload() {
  if (!file.value || !canUpload.value) return
  uploading.value = true
  try {
    await uploadAsset(
      file.value,
      uploadIsDecorative.value ? '' : uploadAltText.value.trim(),
      uploadIsDecorative.value
    )
    resetUpload()
    snackbar.add({
      message: 'Afbeelding geüpload.',
      theme: SnackbarTheme.success,
    })
    await load()
  } catch (error: unknown) {
    snackbar.add({ message: errorMessage(error), theme: SnackbarTheme.error })
  } finally {
    uploading.value = false
  }
}

async function onPdfUploaded() {
  resetUpload()
  snackbar.add({ message: 'Pdf geüpload.', theme: SnackbarTheme.success })
  await load()
}

function resetUpload() {
  file.value = null
  uploadAltText.value = ''
  uploadIsDecorative.value = false
}

function showExisting(existing: AkAsset) {
  resetUpload()
  onlyNeedsAttention.value = false
  search.value = existing.filename
}

function onReplaced(updated: AkAsset) {
  assetToReplace.value = null
  replaceAsset(updated)
  snackbar.add({
    message: `Nieuwe versie van "${updated.title || updated.filename}" staat online.`,
    theme: SnackbarTheme.success,
  })
}

async function askDelete(asset: AkAsset) {
  assetToDelete.value = asset
  deleteUsage.value = null
  deleteDialog.value = true
  try {
    const response = await getAssetUsage(asset.id)
    if (assetToDelete.value?.id === asset.id) deleteUsage.value = response.data
  } catch {
    deleteUsage.value = []
  }
}

async function onDelete() {
  const asset = assetToDelete.value
  if (!asset) return
  try {
    await deleteAsset(asset.id)
    assets.value = assets.value.filter((item) => item.id !== asset.id)
    delete drafts.value[asset.id]
    snackbar.add({
      message: isDocument(asset) ? 'Pdf verwijderd.' : 'Afbeelding verwijderd.',
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    snackbar.add({ message: errorMessage(error), theme: SnackbarTheme.error })
  } finally {
    assetToDelete.value = null
  }
}

async function copyText(text: string, confirmation: string) {
  try {
    await navigator.clipboard.writeText(text)
    snackbar.add({ message: confirmation, theme: SnackbarTheme.success })
  } catch {
    // Clipboard access is blocked in some browsers/contexts; showing the
    // snippet still lets the editor copy it by hand.
    snackbar.add({
      message: text,
      theme: SnackbarTheme.error,
      duration: 12000,
    })
  }
}

function errorMessage(error: unknown): string {
  return requestErrorMessage(error)
}
</script>

<style scoped>
.ar-panel h2.ar-panel__title {
  line-height: var(--ar-leading-normal);
}

.library-search {
  flex: 1 1 14rem;
  max-width: 18rem;
}

.library-filter {
  margin-left: auto;
}

.media-list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.doc-icon {
  width: 3rem;
  height: 3rem;
  margin: auto;
  color: var(--ar-text-muted);
}

.ar-media__thumb {
  display: flex;
}

.replace-intro {
  margin: 0 0 var(--ar-space-2);
}

.replace-usage {
  margin: 0 0 var(--ar-space-3);
  padding-left: 1.25rem;
}

.ar-media__thumb img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.ar-media__name {
  margin: 0;
}

.source {
  word-break: break-all;
  margin-top: var(--ar-space-1);
}

.ar-pageheader__actions .ar-button {
  text-decoration: none;
}
</style>
