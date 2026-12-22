<template>
  <v-dialog v-model="open" max-width="900" scrollable>
    <v-card>
      <v-card-title>
        {{ showUpload ? 'Nieuwe pdf uploaden' : texts.title }}
      </v-card-title>

      <v-card-text>
        <AkPdfUploadForm
          v-if="showUpload"
          submit-label="Uploaden en invoegen"
          cancel-label="Terug naar de lijst"
          existing-label="Bestaande invoegen"
          @uploaded="onUploaded"
          @existing="choose"
          @cancel="showUpload = false"
        />

        <template v-else>
          <p v-if="loading" class="ar-field__hint">Mediabibliotheek laden…</p>
          <p v-else-if="assets.length === 0" class="ar-empty">
            {{ texts.empty }}
            <router-link v-if="kind === 'image'" :to="{ name: 'media' }">
              Ga naar Media om er een te uploaden.
            </router-link>
          </p>

          <div class="picker-toolbar">
            <div v-if="assets.length > 0" class="ar-search picker-search">
              <ArIcon name="search" />
              <label class="ar-visually-hidden" for="picker-search">
                {{ texts.search }}
              </label>
              <input
                id="picker-search"
                v-model="query"
                class="ar-input"
                type="search"
                :placeholder="texts.search"
              />
            </div>
            <button
              v-if="kind === 'document'"
              type="button"
              class="ar-button ar-button--secondary"
              @click="showUpload = true"
            >
              <ArIcon name="upload" />
              Nieuwe pdf uploaden
            </button>
          </div>

          <ul v-if="assets.length > 0" class="picker-grid">
            <li v-for="asset in filtered" :key="asset.id" class="picker-card">
              <button
                type="button"
                class="picker-item"
                :aria-label="`${texts.noun} ${asset.title || asset.filename} invoegen`"
                @click="choose(asset)"
              >
                <span class="ar-media__thumb picker-thumb">
                  <ArIcon
                    v-if="kind === 'document'"
                    name="document"
                    class="picker-doc-icon"
                  />
                  <img v-else :src="asset.url" :alt="asset.alt_text ?? ''" />
                </span>
                <span v-if="asset.title" class="picker-title">
                  {{ asset.title }}
                </span>
                <span class="picker-name">{{ asset.filename }}</span>
                <span v-if="kind === 'document'" class="picker-meta">
                  {{ formatDimensions(asset) }} ·
                  {{ formatBytes(asset.byte_size) }} ·
                  {{ formatShortDate(asset.create_dt) }}
                </span>
                <ArStatus
                  v-if="attentionReason(asset)"
                  variant="draft"
                  :label="attentionReason(asset) ?? ''"
                  class="picker-warning"
                />
              </button>
              <a
                v-if="kind === 'document'"
                class="picker-view"
                :href="asset.url"
                target="_blank"
                rel="noopener"
              >
                <ArIcon name="external" />
                Bekijken
                <span class="ar-visually-hidden">
                  {{ asset.title || asset.filename }} (opent in nieuw tabblad)
                </span>
              </a>
            </li>
          </ul>
          <p v-if="assets.length > 0 && filtered.length === 0" class="ar-empty">
            Niets gevonden voor “{{ query }}”.
          </p>
        </template>
      </v-card-text>

      <v-card-actions class="justify-end">
        <button
          type="button"
          class="ar-button ar-button--secondary"
          @click="open = false"
        >
          Annuleren
        </button>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
import AkPdfUploadForm from '@/components/AkPdfUploadForm.vue'
import ArIcon from '@/components/ui/ArIcon.vue'
import ArStatus from '@/components/ui/ArStatus.vue'
import { getAssets } from '@/services/ak-assets'
import {
  attentionReason,
  formatBytes,
  formatDimensions,
  isDocument,
  markdownForAsset,
} from '@/composables/useAkAssets'
import { useSnackbarStore, SnackbarTheme } from '@/store/snackbar'
import { formatShortDate } from '@/utils/formatDate'
import type { AkAsset } from '@/types/ak'

// A picker, not a manager: renaming and deleting live in
// views/MediaLibrary.vue, so an editor never accidentally deletes a file while
// looking for one. Uploading a new PDF is the exception: it is the step an
// editor writing a text needs most, and it inserts the result straight away.
const open = defineModel<boolean>({ required: true })
const props = withDefaults(defineProps<{ kind?: 'image' | 'document' }>(), {
  kind: 'image',
})
const emit = defineEmits<{
  insert: [markdown: string]
  pick: [asset: AkAsset]
}>()

const texts = computed(() =>
  props.kind === 'document'
    ? {
        title: 'Document invoegen',
        empty: "Er staan nog geen pdf's in de mediabibliotheek.",
        search: 'Zoeken op titel of bestandsnaam',
        noun: 'Document',
      }
    : {
        title: 'Afbeelding invoegen',
        empty: 'Er staan nog geen afbeeldingen in de mediabibliotheek.',
        search: 'Zoeken op bestandsnaam of alt-tekst',
        noun: 'Afbeelding',
      }
)

const snackbar = useSnackbarStore()
const assets = ref<AkAsset[]>([])
const loading = ref(false)
const query = ref('')
const showUpload = ref(false)

const filtered = computed(() => {
  const needle = (query.value ?? '').trim().toLowerCase()
  if (!needle) return assets.value
  return assets.value.filter(
    (asset) =>
      asset.filename.toLowerCase().includes(needle) ||
      (asset.alt_text ?? '').toLowerCase().includes(needle) ||
      (asset.title ?? '').toLowerCase().includes(needle)
  )
})

// Fetched each time the dialog opens rather than once on mount: an editor
// often uploads in another tab and comes straight back here, and a stale list
// would not show the image they just added.
watch(open, async (isOpen) => {
  if (!isOpen) return
  showUpload.value = false
  query.value = ''
  loading.value = true
  try {
    const response = await getAssets()
    assets.value = response.data.filter(
      (asset) => isDocument(asset) === (props.kind === 'document')
    )
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error),
      theme: SnackbarTheme.error,
    })
  } finally {
    loading.value = false
  }
})

function choose(asset: AkAsset, message = 'Document ingevoegd') {
  if (props.kind === 'document') {
    emit('pick', asset)
    snackbar.add({
      message: `${message}: ${asset.title || asset.filename}.`,
      theme: SnackbarTheme.success,
    })
  } else {
    emit('insert', markdownForAsset(asset))
  }
  open.value = false
}

function onUploaded(asset: AkAsset) {
  choose(asset, 'Pdf geüpload en ingevoegd')
}

function errorMessage(error: unknown): string {
  return typeof error === 'object' && error !== null && 'data' in error
    ? String(error.data)
    : 'Er is iets misgegaan.'
}
</script>

<style scoped>
.picker-toolbar {
  display: flex;
  align-items: center;
  gap: var(--ar-space-3);
  margin-bottom: var(--ar-space-4);
}

.picker-search {
  flex: 1;
  max-width: none;
}

.picker-card {
  display: flex;
  flex-direction: column;
  gap: var(--ar-space-1);
}

.picker-meta {
  font-size: var(--ar-size-12);
  color: var(--ar-text-muted);
}

.picker-view {
  display: inline-flex;
  align-items: center;
  gap: var(--ar-space-1);
  align-self: flex-start;
  font-size: var(--ar-size-13);
}

.picker-view svg {
  width: 0.9rem;
  height: 0.9rem;
}

.picker-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(11rem, 1fr));
  gap: var(--ar-space-3);
  list-style: none;
  padding: 0;
  margin: 0;
}

.picker-item {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--ar-space-2);
  width: 100%;
  padding: var(--ar-space-2);
  border: var(--ar-border-hairline) solid var(--ar-border-subtle);
  border-radius: var(--ar-radius-lg);
  background: var(--ar-surface-raised);
  color: var(--ar-text-default);
  text-align: left;
  transition: border-color var(--ar-duration-fast) var(--ar-ease);
}

.picker-item:hover {
  border-color: var(--ar-action-primary-bg);
}

.picker-thumb {
  width: 100%;
}

.picker-thumb img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.picker-doc-icon {
  width: 2.5rem;
  height: 2.5rem;
  margin: auto;
  color: var(--ar-text-muted);
}

.picker-title {
  font-weight: 600;
}

.picker-name {
  font-family: var(--ar-font-mono);
  font-size: var(--ar-size-12);
  word-break: break-all;
}

.picker-warning {
  white-space: normal;
}
</style>
