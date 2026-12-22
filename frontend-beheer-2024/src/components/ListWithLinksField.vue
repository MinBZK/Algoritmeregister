<template>
  <div class="pb-6">
    <v-card ref="container" rounded="0" flat border class="wrapper">
      <v-row v-for="(row, n) in content" :key="n">
        <v-col cols="4">
          <v-combobox
            :key="`combobox-${n}-${comboboxKeys[n] ?? 0}`"
            :model-value="row.title"
            density="compact"
            hide-details="auto"
            rounded="0"
            clearable
            variant="outlined"
            :rules="[() => validateTitle(row.title, row.link)]"
            :aria-label="`Rij ${n + 1}, kolom 1: ${
              columnOneLabel ?? 'kolom 1'
            }`"
            :items="items"
            @focus="showFeedback = true"
            @update:model-value="
              (e: string | null) => handleUpdate(n, 'title', e)
            "
          />
          <div
            v-if="items?.length"
            class="suggestion-hint"
            aria-live="polite"
            aria-atomic="true"
          >
            <template v-if="suggestions[n]">
              Bedoelde u soms:
              <button
                class="suggestion-button"
                :aria-label="`Suggestie overnemen: ${suggestions[n]}`"
                :title="suggestions[n]!"
                @click="acceptSuggestion(n, suggestions[n]!)"
              >
                {{ suggestions[n] }}</button
              >?
            </template>
          </div>
        </v-col>
        <v-col>
          <v-text-field
            :model-value="row.link"
            hide-details="auto"
            density="compact"
            variant="outlined"
            :aria-label="`Rij ${n + 1}, kolom 2: ${
              columnTwoLabel ?? 'kolom 2'
            }`"
            :rules="[() => validateLink(row.link, row.title)]"
            @update:model-value="(e: string) => handleUpdate(n, 'link', e)"
            @focus="showFeedback = true"
            @blur="handleBlur"
          />
        </v-col>
        <v-col cols="1">
          <v-btn
            block
            flat
            border
            rounded="0"
            class="remove-button"
            :aria-label="`Rij ${n + 1} verwijderen`"
            @click="removeField(n)"
          >
            <v-icon aria-hidden="true"> mdi-minus </v-icon>
          </v-btn>
        </v-col>
      </v-row>
      <v-row>
        <v-btn
          rounded="0"
          variant="outlined"
          border
          class="add-button"
          color="blue-lighten-1"
          aria-label="Rij toevoegen"
          @click="addField"
        >
          <v-icon aria-hidden="true"> mdi-plus </v-icon>
        </v-btn>
      </v-row>
    </v-card>
    <editor-feedback
      v-show="showFeedback"
      :help-text="helpText"
      :active="showFeedback"
    />
  </div>
</template>

<script setup lang="ts">
import { ListWithLinks } from '@/types/form'
import type { Rule } from '@/types/form'
import EditorFeedback from '@/components/features/algorithm/editor/EditorFeedback.vue'
import { useFormDataStore } from '@/store/form-data'
import Fuse from 'fuse.js'
import {
  getListWithLinksValidationError,
  isListWithLinksLinkRequired,
  isValidUrl,
  listWithLinksRequiredMessage,
  listWithLinksUrlMessage,
} from '@/utils/form'

const showFeedback = ref<boolean>(false)
const container = ref<{ $el: HTMLElement } | null>(null)
const suggestions = ref<Record<number, string | null>>({})
const comboboxKeys = ref<Record<number, number>>({})
const dataStore = useFormDataStore()

const props = defineProps<{
  content?: ListWithLinks[]
  fieldKey: string
  fieldTitle: string
  helpText?: string
  rules?: Rule[]
  items?: string[]
  columnOneLabel?: string
  columnTwoLabel?: string
}>()

const emit = defineEmits<{
  (e: 'update:content', value: ListWithLinks[]): void
  (e: 'blur'): void
}>()

const computeSuggestion = (value: string, index: number) => {
  const candidates = props.items
  if (!candidates?.length || !value?.trim()) {
    suggestions.value[index] = null
    return
  }
  // No suggestion needed when the value is already an exact match.
  if (candidates.includes(value)) {
    suggestions.value[index] = null
    return
  }
  const fuse = new Fuse(candidates, {
    threshold: 0.4,
    ignoreLocation: true,
    minMatchCharLength: 2,
  })
  const results = fuse.search(value)
  suggestions.value[index] = results.length > 0 ? results[0].item : null
}

const acceptSuggestion = (index: number, suggestion: string) => {
  suggestions.value[index] = null
  comboboxKeys.value[index] = (comboboxKeys.value[index] ?? 0) + 1
  let newContent = [...props.content!]
  newContent[index]!.title = suggestion
  emit('update:content', newContent)
  nextTick(() => {
    const allInputs =
      container.value?.$el.querySelectorAll<HTMLElement>('input')
    // Each row has 2 inputs (combobox + link field); index * 2 = the combobox for that row
    allInputs?.[index * 2]?.focus()
  })
}

const addField = () => {
  const withExtraField = (props.content || []).concat({
    title: null,
    link: null,
  })
  emit('update:content', withExtraField)
  nextTick(() => {
    const allInputs =
      container.value?.$el.querySelectorAll<HTMLElement>('input')
    if (!allInputs || allInputs.length === 0) return
    allInputs[allInputs.length - 2]?.focus()
  })
}

const validateTitle = (title: string | null, link: string | null) => {
  const hasTitle = !!title?.trim()
  const hasLink = !!link?.trim()
  if (!hasTitle && hasLink) return listWithLinksRequiredMessage
  return true
}

const validateLink = (link: string | null, title: string | null) => {
  const hasTitle = !!title?.trim()
  const hasLink = !!link?.trim()
  if (isListWithLinksLinkRequired(props.fieldKey) && hasTitle && !hasLink)
    return listWithLinksRequiredMessage
  if (!link) return true
  return isValidUrl(link) || listWithLinksUrlMessage
}

const syncComponentError = (rows?: ListWithLinks[]) => {
  const validationResult = getListWithLinksValidationError(
    props.fieldKey,
    rows ?? null
  )
  dataStore.setComponentFieldError(
    props.fieldKey,
    validationResult !== true
      ? {
          title: props.fieldTitle,
          message: String(validationResult),
        }
      : null
  )
}

watch(
  () => props.content,
  (rows) => {
    syncComponentError(rows)
  },
  { deep: true, immediate: true }
)

onBeforeUnmount(() => {
  dataStore.setComponentFieldError(props.fieldKey, null)
})

const handleBlur = () => {
  showFeedback.value = false
  emit('blur')
}

const removeField = (entry: number) => {
  let newContent = [...props.content!]
  if (entry === 0) {
    newContent.shift()
  }
  newContent.splice(entry, entry)
  suggestions.value[entry] = null
  emit('update:content', newContent)
}

const handleUpdate = (
  entry: number,
  key: 'title' | 'link',
  value: string | null
) => {
  let newContent = [...props.content!]
  if (value?.length === 0) {
    value = null
  }
  newContent[entry]![key] = value
  if (key === 'title') {
    computeSuggestion(value ?? '', entry)
  }
  emit('update:content', newContent)
}
</script>

<style scoped lang="scss">
.wrapper {
  padding: 1em;
  border-color: rgb(172, 172, 172);
  :deep(input) {
    font-size: 0.9em;
  }
}

.add-button {
  margin: 12px;
}

.remove-button {
  border-color: rgb(172, 172, 172);
}

:deep(.v-row + .v-row) {
  margin-top: 0;
}

.suggestion-hint {
  display: flex;
  align-items: baseline;
  gap: 0.25em;
  font-size: 0.8em;
  color: #1565c0;
  margin-top: 4px;
  padding-left: 2px;
  white-space: nowrap;
}

.suggestion-button {
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
  font-size: inherit;
  color: inherit;
  font-weight: 600;
  text-decoration: underline;

  &:hover {
    color: #0d47a1;
  }

  &:focus-visible {
    outline: 2px solid #1565c0;
    outline-offset: 2px;
    border-radius: 2px;
  }
}
</style>
