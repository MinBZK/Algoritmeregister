<template>
  <form class="pdf-upload" @submit.prevent="onUpload">
    <ArFileDropzone
      v-if="!embedded"
      v-model="file"
      accept="application/pdf,.pdf"
      :prompt="
        replaceAsset
          ? 'Sleep de nieuwe versie hierheen'
          : 'Sleep een pdf hierheen'
      "
      :max-bytes="constraints?.max_bytes"
      :error="fileError"
    />

    <div class="ar-field">
      <label class="ar-field__label" :for="`${uid}-title`">
        Titel (wordt de linktekst)
      </label>
      <input
        :id="`${uid}-title`"
        v-model="title"
        class="ar-input"
        type="text"
        :aria-describedby="`${uid}-title-hint`"
      />
      <p :id="`${uid}-title-hint`" class="ar-field__hint">
        <template v-if="replaceAsset">
          Leeg laten: de titel blijft "{{ replaceAsset.title }}". Een nieuwe
          titel verandert de linkteksten in bestaande teksten niet.
        </template>
        <template v-else>
          Leeg laten: de titel uit de pdf wordt gebruikt. In een tekst wordt de
          link "{{ title.trim() || 'Titel' }} (PDF)".
        </template>
      </p>
    </div>

    <label class="ar-check">
      <input v-model="confirmed" type="checkbox" />
      Ik heb deze pdf gecontroleerd op toegankelijkheid, bijv. met PAC
      (leesvolgorde, koppen, tabellen, contrast).
    </label>
    <p class="ar-field__hint">
      De upload controleert zelf tags, titel, taal, alt-teksten en actieve
      inhoud zoals JavaScript. Leesvolgorde en contrast kan alleen een mens
      beoordelen.
    </p>

    <div v-if="duplicate" class="pdf-upload__problems" role="alert">
      <p class="pdf-upload__problems-heading">{{ duplicate.message }}</p>
      <p class="pdf-upload__duplicate-hint">
        Dezelfde pdf staat maar één keer in de mediabibliotheek, zodat elke link
        naar hetzelfde adres wijst.
      </p>
      <button
        v-if="existingLabel"
        type="button"
        class="ar-button ar-button--primary ar-button--sm"
        @click="emit('existing', duplicate.existing_asset)"
      >
        {{ existingLabel }}
      </button>
    </div>

    <div v-if="problems" class="pdf-upload__problems" role="alert">
      <p class="pdf-upload__problems-heading">{{ problems.heading }}</p>
      <ul v-if="problems.items.length > 0">
        <li v-for="item in problems.items" :key="item">{{ item }}</li>
      </ul>
    </div>

    <div v-if="!embedded" class="pdf-upload__actions">
      <button
        type="button"
        class="ar-button ar-button--secondary"
        @click="emit('cancel')"
      >
        {{ cancelLabel }}
      </button>
      <button
        type="submit"
        class="ar-button ar-button--primary"
        :class="{ 'is-loading': uploading }"
        :disabled="!canUpload || uploading"
      >
        <ArIcon name="upload" />
        {{ replaceAsset ? 'Vervangen' : submitLabel }}
      </button>
    </div>
    <p
      v-if="!embedded && file && !fileError && !confirmed"
      class="ar-field__hint"
    >
      Bevestig dat je de pdf hebt gecontroleerd.
    </p>
  </form>
</template>

<script setup lang="ts">
import ArFileDropzone from '@/components/ui/ArFileDropzone.vue'
import ArIcon from '@/components/ui/ArIcon.vue'
import {
  getAssetConstraints,
  replaceAssetFile,
  uploadAsset,
} from '@/services/ak-assets'
import {
  duplicateFrom,
  isPdfFile,
  requestErrorMessage,
  splitProblems,
  validateFile,
} from '@/composables/useAkAssets'
import type { AkAsset, AkAssetConstraints, AkDuplicateAsset } from '@/types/ak'

const props = withDefaults(
  defineProps<{
    replaceAsset?: AkAsset | null
    embedded?: boolean
    submitLabel?: string
    cancelLabel?: string
    existingLabel?: string | null
  }>(),
  {
    replaceAsset: null,
    embedded: false,
    submitLabel: 'Uploaden',
    cancelLabel: 'Annuleren',
    existingLabel: null,
  }
)
const emit = defineEmits<{
  uploaded: [asset: AkAsset]
  existing: [asset: AkAsset]
  cancel: []
}>()

const uid = useId()
const file = defineModel<File | null>('file', { default: null })
const title = ref('')
const confirmed = ref(false)
const uploading = ref(false)
const problems = ref<{ heading: string; items: string[] } | null>(null)
const duplicate = ref<AkDuplicateAsset | null>(null)
const constraints = ref<AkAssetConstraints | null>(null)

const fileError = computed(() => {
  if (!file.value) return null
  if (!isPdfFile(file.value)) return 'Kies een pdf-bestand.'
  return validateFile(file.value, constraints.value)
})

const canUpload = computed(
  () => file.value !== null && fileError.value === null && confirmed.value
)

onMounted(async () => {
  try {
    constraints.value = (await getAssetConstraints()).data
  } catch {
    constraints.value = null
  }
})

watch(file, clearMessages)

function clearMessages() {
  problems.value = null
  duplicate.value = null
}

async function onUpload() {
  if (!file.value || !canUpload.value) return
  uploading.value = true
  clearMessages()
  const document = {
    title: title.value.trim(),
    a11yConfirmed: confirmed.value,
  }
  try {
    const response = props.replaceAsset
      ? await replaceAssetFile(props.replaceAsset.id, file.value, document)
      : await uploadAsset(file.value, '', false, document)
    file.value = null
    title.value = ''
    confirmed.value = false
    emit('uploaded', response.data)
  } catch (error: unknown) {
    duplicate.value = duplicateFrom(error)
    if (!duplicate.value) {
      problems.value = splitProblems(requestErrorMessage(error))
    }
  } finally {
    uploading.value = false
  }
}

defineExpose({ upload: onUpload, canUpload, uploading })
</script>

<style scoped>
.pdf-upload {
  display: flex;
  flex-direction: column;
  gap: var(--ar-space-3);
}

.pdf-upload__problems {
  padding: var(--ar-space-3) var(--ar-space-4);
  border-left: 4px solid var(--ar-danger, #d52b1e);
  background: var(--ar-surface-sunken);
}

.pdf-upload__problems-heading {
  margin: 0 0 var(--ar-space-2);
  font-weight: 600;
}

.pdf-upload__duplicate-hint {
  margin: 0 0 var(--ar-space-2);
}

.pdf-upload__problems ul {
  margin: 0;
  padding-left: 1.25rem;
}

.pdf-upload__actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--ar-space-2);
}
</style>
