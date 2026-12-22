<template>
  <div :class="{ 'unsaved-changes': unsavedChange }">
    <v-textarea
      v-if="type === 'name-textarea'"
      rounded="0"
      :model-value="content"
      :hint="fieldProperties.help_text"
      :aria-labelledby="labelId"
      :aria-describedby="instructionsId"
      class="name-textarea"
      rows="1"
      auto-grow
      variant="outlined"
      :counter="fieldProperties.maxLength"
      :rules="fieldProperties.rules"
      @update:focused="emit('update:focus')"
      @update:model-value="
        (newValue: string) => emit('update:content', newValue)
      "
    />
    <input
      v-else-if="type === 'fixed'"
      type="text"
      readonly
      :value="content ?? ''"
      :aria-labelledby="labelId"
      :aria-describedby="instructionsId"
      class="fixed-display"
    />
    <editor-field
      v-else-if="type === 'rich-textarea' || type === 'textarea'"
      :content="contentAsString"
      :allowed-html-tags="fieldProperties.allowedHtmlTags"
      :help-text="fieldProperties.help_text"
      :counter="fieldProperties.maxLength ?? 100"
      :rules="fieldProperties.rules"
      :spellcheck="fieldProperties.spellcheck"
      :label-id="labelId"
      :instructions-id="instructionsId"
      @update:content="(newValue: string) => emit('update:content', newValue)"
      @update:focused="emit('update:focus')"
      @blur="emit('blur')"
    />
    <v-select
      v-else-if="type === 'select'"
      ref="select"
      rounded="0"
      :model-value="content as string"
      :items="fieldProperties.allowedItems!"
      :rules="fieldProperties.rules"
      :aria-labelledby="labelId"
      :aria-describedby="instructionsId"
      clearable
      variant="outlined"
      @update:model-value="
        (newValue: string | null) => emit('update:content', newValue)
      "
    />
    <v-select
      v-else-if="type === 'multi-select'"
      ref="select"
      rounded="0"
      :model-value="content as string[]"
      :items="fieldProperties.allowedItems!"
      :rules="fieldProperties.rules"
      :aria-labelledby="labelId"
      :aria-describedby="instructionsId"
      multiple
      clearable
      variant="outlined"
      @update:model-value="
        (newValue: readonly string[]) => emit('update:content', newValue)
      "
    />
    <v-combobox
      v-else-if="type === 'optional-select'"
      ref="combobox"
      rounded="0"
      :model-value="content as string[]"
      :items="fieldProperties.recommendedItems!"
      :rules="fieldProperties.rules"
      :aria-labelledby="labelId"
      :aria-describedby="instructionsId"
      multiple
      chips
      clearable
      variant="outlined"
      @update:model-value="
        (newValue) => emit('update:content', newValue as string[])
      "
    />
    <list-with-links-field
      v-else-if="type === 'list-with-links'"
      :content="content as ListWithLinks[]"
      :field-key="fieldKey"
      :field-title="fieldProperties.title"
      :rules="fieldProperties.rules"
      :help-text="fieldProperties.help_text"
      :items="fieldProperties.recommendedItems"
      :column-one-label="fieldProperties.columnOneLabel"
      :column-two-label="fieldProperties.columnTwoLabel"
      @update:content="(newValue) => emit('update:content', newValue)"
      @blur="emit('blur')"
    />
  </div>
</template>

<script setup lang="ts">
import { FormFieldProperties, ListWithLinks } from '@/types/form'
import type { FormFieldValue } from '@/types/form'
import EditorField from '@/components/features/algorithm/editor/EditorField.vue'
import ListWithLinksField from './ListWithLinksField.vue'

const props = defineProps<{
  content?: string | string[] | null | ListWithLinks[]
  type: string | undefined
  fieldProperties: FormFieldProperties
  fieldKey: string
  unsavedChange: boolean
  editorId: string
  labelId?: string
  instructionsId?: string
}>()

const contentAsString = computed(() =>
  typeof props.content === 'string' ? props.content : undefined
)

const emit = defineEmits<{
  (e: 'update:content', value: FormFieldValue): void
  (e: 'update:focus'): void
  (e: 'showC3poMenu'): void
  (e: 'blur'): void
}>()

// refs to the individual components
const select = ref()
</script>

<style scoped lang="scss">
// Make the field use a big font size
.name-textarea :deep(.v-field__input) {
  font-size: 3em !important;
}

.fixed-display {
  display: block;
  width: 100%;
  font-size: 1rem;
  margin: 0;
  padding: 8px 0;
  border: 0;
  background-color: transparent;
  color: inherit;
  font-family: inherit;
  line-height: inherit;
}

// Make text bold on unsaved changes
.unsaved-changes {
  :deep(.v-field__input) {
    font-weight: bold !important;
  }
  :deep(.ql-editor) {
    font-weight: bold !important;
  }
}

// small counter adjustment so it doesn't hit the head of the field below it.
:deep(.v-counter) {
  margin-bottom: 0.4em !important;
  margin-top: -0.4em !important;
}
</style>
