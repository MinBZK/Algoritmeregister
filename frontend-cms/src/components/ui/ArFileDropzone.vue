<template>
  <div>
    <label
      class="ar-dropzone file-dropzone"
      :class="{
        'is-active': dragging,
        'has-file': modelValue && !error,
        'has-error': modelValue && error,
      }"
      :for="inputId"
      @dragenter.prevent="dragging = true"
      @dragover.prevent="dragging = true"
      @dragleave.prevent="dragging = false"
      @drop.prevent="onDrop"
    >
      <span v-if="modelValue" class="chosen-file">
        <ArIcon
          :name="isPdfFile(modelValue) ? 'document' : 'image'"
          class="chosen-file__icon"
        />
        <span class="chosen-file__text">
          <span class="chosen-file__label">
            <ArIcon :name="error ? 'alert' : 'check'" />
            {{ error ? 'Dit bestand kan niet' : 'Gekozen bestand' }}
          </span>
          <span class="chosen-file__name">{{ modelValue.name }}</span>
          <span class="ar-dropzone__hint">
            {{ formatBytes(modelValue.size) }} ·
            <span class="choose-file">ander bestand kiezen</span>
          </span>
        </span>
      </span>
      <template v-else>
        <ArIcon name="upload" />
        <span>{{ prompt }}</span>
        <span class="ar-dropzone__hint">
          of <span class="choose-file">kies een bestand</span>
          <template v-if="maxBytes">
            — maximaal {{ formatBytes(maxBytes) }}
          </template>
        </span>
      </template>
      <input
        :id="inputId"
        ref="input"
        type="file"
        :accept="accept"
        @change="onChosen"
      />
    </label>
    <p class="ar-visually-hidden" aria-live="polite">
      <template v-if="modelValue">
        Gekozen: {{ modelValue.name }} ({{ formatBytes(modelValue.size) }})
      </template>
    </p>
    <button
      v-if="modelValue"
      type="button"
      class="ar-button ar-button--secondary remove-file"
      @click="remove"
    >
      <ArIcon name="trash" />
      Bestand verwijderen
    </button>
    <p v-if="error" class="ar-field__error" role="alert">{{ error }}</p>
  </div>
</template>

<script setup lang="ts">
import ArIcon from '@/components/ui/ArIcon.vue'
import { formatBytes, isPdfFile } from '@/composables/useAkAssets'

const props = defineProps<{
  modelValue: File | null
  accept: string
  prompt: string
  maxBytes?: number | null
  error?: string | null
}>()
const emit = defineEmits<{ 'update:modelValue': [file: File | null] }>()

const inputId = `${useId()}-file`
const input = useTemplateRef<HTMLInputElement>('input')
const dragging = ref(false)

watch(
  () => props.modelValue,
  (file) => {
    if (!file && input.value) input.value.value = ''
  }
)

function onChosen(event: Event) {
  emit(
    'update:modelValue',
    (event.target as HTMLInputElement).files?.[0] ?? null
  )
}

function onDrop(event: DragEvent) {
  dragging.value = false
  const dropped = event.dataTransfer?.files?.[0]
  if (dropped) emit('update:modelValue', dropped)
}

function remove() {
  emit('update:modelValue', null)
  input.value?.focus()
}
</script>

<style scoped>
.file-dropzone {
  position: relative;
  cursor: pointer;
}

.file-dropzone:focus-within {
  outline: 3px solid var(--ar-focus-ring);
  outline-offset: 2px;
}

.choose-file {
  text-decoration: underline;
}

.file-dropzone.has-file {
  border-style: solid;
  border-color: var(--ar-status-live-dot);
  background: var(--ar-status-live-bg);
}

.file-dropzone.has-error {
  border-style: solid;
  border-color: var(--ar-danger, #d52b1e);
}

.chosen-file {
  display: flex;
  align-items: center;
  gap: var(--ar-space-4);
  text-align: left;
}

.file-dropzone .chosen-file__icon {
  width: 2.5rem;
  height: 2.5rem;
  flex-shrink: 0;
  color: var(--ar-text-default);
}

.chosen-file__text {
  display: flex;
  flex-direction: column;
  gap: var(--ar-space-1);
}

.chosen-file__label {
  display: inline-flex;
  align-items: center;
  gap: var(--ar-space-1);
  font-size: var(--ar-size-13);
  font-weight: 600;
  color: var(--ar-status-live-text);
}

.has-error .chosen-file__label {
  color: var(--ar-danger, #d52b1e);
}

.file-dropzone .chosen-file__label svg {
  width: 1rem;
  height: 1rem;
  color: inherit;
}

.chosen-file__name {
  font-size: var(--ar-size-15);
  font-weight: 600;
  color: var(--ar-text-default);
  word-break: break-all;
}

.remove-file {
  margin-top: var(--ar-space-2);
}
</style>
