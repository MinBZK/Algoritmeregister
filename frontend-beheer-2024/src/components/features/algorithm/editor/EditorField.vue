<template>
  <div class="pb-6">
    <div
      ref="quillEditor"
      :class="['editor', enabledClasses]"
      @click="editorFocused = true"
    />
    <editor-feedback
      v-show="editorFocused"
      :error-messages="errorMessages"
      :help-text="helpText"
      :max-char-count="counter"
      :char-count="countWithoutHTMLTags(content || '')"
      :active="editorFocused"
    />
  </div>
</template>

<script setup lang="ts">
import { onClickOutside } from '@vueuse/core'
import {
  countWithoutHTMLTags,
  toRichTextFormat,
  initSpellchecker,
  sanitizeHtmlForQuill,
} from '@/utils/editor'
import type { SpellcheckInstance } from '@/utils/editor'
import type { Rule } from '@/types/form'
import EditorFeedback from '@/components/features/algorithm/editor/EditorFeedback.vue'
import keyBindings from 'quill/modules/keyboard'
import Quill from 'quill'
import { useAuthStore } from '@/store/auth'
import 'quill/dist/quill.snow.css'

const props = defineProps<{
  content?: string
  helpText?: string
  rules?: Rule[]
  counter?: number
  allowedHtmlTags?: string[]
  spellcheck?: boolean
  labelId?: string
  instructionsId?: string
}>()

const emit = defineEmits<{
  (e: 'update:content', modelValue: string): void
  (e: 'update:focused'): void
  (e: 'blur'): void
}>()

const authStore = useAuthStore()
const token = ref(authStore.keycloak.idToken)

const quillEditor = ref<HTMLElement | null>(null)
let quill: Quill | null = null
const content = toRef(props, 'content')
const isSettingContent = ref(false)

// Spell-check state
let wscInstance: SpellcheckInstance | null = null
let isInitializing = false
const hasLiveInstance = ref(false)

function startSpellcheck() {
  if (
    !quill ||
    props.spellcheck === false ||
    isInitializing ||
    hasLiveInstance.value
  )
    return
  isInitializing = true
  initSpellchecker(quill.root, authStore.APIurl, token.value || '')
    .then((instance) => {
      wscInstance = instance
      hasLiveInstance.value = true
    })
    .finally(() => {
      isInitializing = false
    })
}

function destroySpellcheck() {
  isInitializing = false
  if (wscInstance) {
    wscInstance.destroy()
    wscInstance = null
  }
  hasLiveInstance.value = false
}

onMounted(() => {
  if (quillEditor.value) {
    quill = new Quill(quillEditor.value, {
      theme: 'snow',
      modules: {
        toolbar: formats.value.length
          ? [[{ list: 'ordered' }, { list: 'bullet' }]]
          : false,
        keyboard: {
          bindings: bindings.value,
        },
      },
    })
    if (props.spellcheck !== false) {
      startSpellcheck()
    }
    // ARIA: associate the label and instructions text with the Quill contenteditable
    if (props.labelId) quill.root.setAttribute('aria-labelledby', props.labelId)
    if (props.instructionsId)
      quill.root.setAttribute('aria-describedby', props.instructionsId)
    // Tab trap fix: intercept Tab before Quill's bubble-phase handler so the browser moves focus
    quill.root.addEventListener(
      'keydown',
      (e: KeyboardEvent) => {
        if (e.key === 'Tab') {
          e.stopImmediatePropagation()
        }
      },
      { capture: true }
    )
    quill.on('text-change', (delta, oldDelta, source) => {
      if (source !== 'user' || isSettingContent.value) return
      const newContent = quill!.root.innerHTML
      emit('update:content', newContent)
    })
    isSettingContent.value = true
    if (content.value) {
      quill.clipboard.dangerouslyPasteHTML(content.value)
    }
    setTimeout(() => {
      isSettingContent.value = false
    }, 50)
  }
})

const formats = computed(() =>
  props.allowedHtmlTags ? toRichTextFormat(props.allowedHtmlTags) : []
)

// Remove keyboard shortcuts based on allowed formats
const bindings = computed(() => {
  const relevantKeyBindingsFormat = ['bold', 'italic', 'underline']
  const bindingsToRemove = relevantKeyBindingsFormat.filter(
    (format) => !formats.value.includes(format)
  )
  const allBindings = keyBindings.DEFAULTS.bindings
  Object.keys(allBindings).forEach((key) => {
    if (bindingsToRemove.includes(key)) {
      allBindings[key].handler = () => false
    }
  })
  const hasListFormat =
    formats.value.filter((format) => format.class === 'list').length !== 0
  if (hasListFormat) {
    return { ...allBindings }
  }
  Object.keys(allBindings).forEach((key) => {
    if (allBindings[key].format) {
      allBindings[key].format = []
    }
  })
  return { ...allBindings }
})

onUnmounted(() => {
  destroySpellcheck()
})

// Add focus functionality
const editorFocused = ref(false)
onClickOutside(quillEditor, () => {
  editorFocused.value = errorMessages.value.length > 0
})

watch(content, (newValue) => {
  if (!quill) return
  const currentHTML = quill.root.innerHTML
  const newHTML = sanitizeHtmlForQuill(newValue || '')
  if (currentHTML !== newHTML) {
    isSettingContent.value = true
    const previousFocus = document.activeElement as HTMLElement | null
    quill.clipboard.dangerouslyPasteHTML(newHTML)
    if (previousFocus && document.activeElement !== previousFocus) {
      previousFocus.focus()
    }
    setTimeout(() => {
      isSettingContent.value = false
    }, 50)
  }

  if (
    props.spellcheck !== false &&
    token.value !== authStore.keycloak.idToken
  ) {
    token.value = authStore.keycloak.idToken
    destroySpellcheck()
    startSpellcheck()
  }
})

watch(
  () => editorFocused.value,
  (newValue) => {
    newValue ? emit('update:focused') : emit('blur')
    if (props.spellcheck !== false) {
      if (token.value !== authStore.keycloak.idToken) {
        token.value = authStore.keycloak.idToken
        destroySpellcheck()
        if (newValue) startSpellcheck()
      } else if (newValue) {
        startSpellcheck()
      } else {
        destroySpellcheck()
      }
    }
  }
)

// Dynamically add classes to editor based on current state
const enabledClasses = computed(() => {
  return {
    'hide-toolbar': formats.value.length === 0,
    focused: editorFocused.value,
    error: errorMessages.value.length > 0,
  }
})

// Get error messages from rules
const errorMessages = computed(() => {
  const errorMessages = [] as string[]
  const noRules = !props.rules?.length
  const isValid = props.rules?.every((rule) => rule(props.content) === true)
  if (noRules || isValid) {
    return errorMessages
  }
  return props.rules?.map((rule) => rule(props.content)) as string[]
})
</script>

<style scoped lang="scss">
.hide-toolbar {
  :deep(.ql-toolbar) {
    display: none;
  }
  :deep(.ql-editor) {
    border-top: 1px solid #ccc;
  }
}

.focused {
  :deep(.ql-editor) {
    border: 2px solid;
    padding: 10.43px 13px;
  }
}

.error {
  :deep(.ql-editor) {
    border-color: rgba(229, 57, 53, 0.8);
  }
}

.editor {
  :deep(.ql-tooltip) {
    display: none !important;
  }
  :deep(.ql-toolbar) {
    display: none;
  }
  :deep(.ql-editor) {
    border: 1px solid #ccc;
    font-family: var(--font-family);
    font-feature-settings: var(--font-feature-settings, normal);
    font-size: 1rem;
    outline: none;
    padding: 10.43px 13px;
  }
  :deep(p) {
    margin: 0.5rem;
  }
}
</style>
