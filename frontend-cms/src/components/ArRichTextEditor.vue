<template>
  <!-- Wrapper so the toolbar Quill inserts next to the editor element is
       still inside this component, where the scoped styles below reach it. -->
  <div class="rich-text">
    <div ref="quillEditor" class="editor" />
    <Transition name="inserted">
      <span
        v-if="inserted"
        class="inserted-mark"
        :style="inserted"
        aria-hidden="true"
      />
    </Transition>
  </div>
</template>

<script setup lang="ts">
import Quill from 'quill'
import 'quill/dist/quill.snow.css'

// Trimmed port of frontend-beheer-2024's EditorField.vue (Quill wrapper) for
// AR static content -- see the internal design notes, "Scoping 4.4".
// Deliberately dropped versus that component: allowedHtmlTags-driven toolbar
// (AR content has exactly one fixed allowlist, AR_CONTENT_ALLOWED_TAGS, not
// a per-field one), spellcheck (cross-app Keycloak token compatibility with
// the shared spellcheck proxy is unverified, out of scope for v1), and
// EditorFeedback (character counter/validation messages -- nothing in this
// CMS enforces a character limit on AR content).

const props = defineProps<{ content?: string; labelledBy?: string }>()
const emit = defineEmits<(e: 'update:content', modelValue: string) => void>()

const quillEditor = ref<HTMLElement | null>(null)
let quill: Quill | null = null
let lastRange: { index: number; length: number } | null = null
const content = toRef(props, 'content')
const isSettingContent = ref(false)
const inserted = ref<Record<string, string> | null>(null)
let insertedTimer: ReturnType<typeof setTimeout> | undefined

// The caret is gone by the time a dialog outside the editor returns, so the
// last known selection decides where the link lands.
function insertLink(text: string, url: string) {
  if (!quill) return
  const range = lastRange ?? {
    index: Math.max(quill.getLength() - 1, 0),
    length: 0,
  }
  if (range.length > 0) quill.deleteText(range.index, range.length, 'user')
  quill.insertText(range.index, text, { link: url }, 'user')
  quill.setSelection(range.index + text.length, 0, 'user')
  markInserted(range.index, text.length)
}

function markInserted(index: number, length: number) {
  if (!quill) return
  const bounds = quill.getBounds(index, length)
  if (!bounds) return
  const container = quill.container
  inserted.value = {
    top: `${container.offsetTop + bounds.top}px`,
    left: `${container.offsetLeft + bounds.left}px`,
    width: `${bounds.width}px`,
    height: `${bounds.height}px`,
  }
  clearTimeout(insertedTimer)
  insertedTimer = setTimeout(() => {
    inserted.value = null
  }, 3000)
}

onBeforeUnmount(() => clearTimeout(insertedTimer))

defineExpose({ insertLink })

// Quill's own output has no wrapper <div> -- strip one from content loaded
// from the database so re-loading doesn't diff against a mismatched shape.
function stripOuterDiv(html: string): string {
  if (!html) return ''
  return html.replace(/^<div[^>]*>/, '').replace(/<\/div>$/, '')
}

onMounted(() => {
  if (!quillEditor.value) return

  quill = new Quill(quillEditor.value, {
    theme: 'snow',
    modules: {
      toolbar: [
        [{ header: [1, 2, 3, false] }],
        ['bold', 'italic'],
        [{ list: 'ordered' }, { list: 'bullet' }],
        ['link'],
      ],
    },
  })

  // Name the editable area itself; a label on the wrapper is not announced.
  quill.root.setAttribute('role', 'textbox')
  quill.root.setAttribute('aria-multiline', 'true')
  if (props.labelledBy) {
    quill.root.setAttribute('aria-labelledby', props.labelledBy)
  }

  // Tab trap fix: intercept Tab before Quill's bubble-phase handler so the
  // browser moves focus, same fix as EditorField.vue.
  quill.root.addEventListener(
    'keydown',
    (e: KeyboardEvent) => {
      if (e.key === 'Tab') {
        e.stopImmediatePropagation()
      }
    },
    { capture: true }
  )

  quill.on('selection-change', (range) => {
    if (range) lastRange = range
  })

  quill.on('text-change', (_delta, _oldDelta, source) => {
    lastRange = quill!.getSelection() ?? lastRange
    if (source !== 'user' || isSettingContent.value) return
    emit('update:content', quill!.root.innerHTML)
  })

  isSettingContent.value = true
  if (content.value) {
    quill.clipboard.dangerouslyPasteHTML(stripOuterDiv(content.value))
  }
  setTimeout(() => {
    isSettingContent.value = false
  }, 50)
})

// Re-sync when content changes from outside this component (e.g. "Ophalen
// in concept" loading a past revision) -- same pattern as EditorField.vue.
watch(content, (newValue) => {
  if (!quill) return
  const currentHTML = quill.root.innerHTML
  const newHTML = stripOuterDiv(newValue || '')
  if (currentHTML === newHTML) return

  isSettingContent.value = true
  quill.clipboard.dangerouslyPasteHTML(newHTML)
  lastRange = null
  setTimeout(() => {
    isSettingContent.value = false
  }, 50)
})
</script>

<style scoped lang="scss">
.rich-text {
  position: relative;
}

.inserted-mark {
  position: absolute;
  margin: -0.15rem -0.25rem;
  padding: 0.15rem 0.25rem;
  box-sizing: content-box;
  border: 2px solid var(--ar-status-live-dot);
  border-radius: var(--ar-radius-md);
  pointer-events: none;
}

.inserted-leave-active {
  transition: opacity 0.6s var(--ar-ease);
}

.inserted-leave-to {
  opacity: 0;
}

// Sits inside the design's .ar-composer (see ArContentEdit.vue): the frame,
// focus ring and toolbar band come from there, so Quill's own borders go.
.editor {
  :deep(.ql-editor) {
    min-height: 16rem;
    padding: var(--ar-space-4);
    font-family: var(--ar-font-ui);
    font-size: var(--ar-size-15);
    line-height: var(--ar-leading-loose);
    color: var(--ar-text-default);
  }
}

:deep(.ql-toolbar.ql-snow) {
  border: 0;
  border-bottom: var(--ar-border-hairline) solid var(--ar-border-subtle);
  background: var(--ar-surface-sunken);
  font-family: var(--ar-font-ui);
}

:deep(.ql-container.ql-snow) {
  border: 0;
}

:deep(.ql-snow .ql-stroke) {
  stroke: var(--ar-text-muted);
}

:deep(.ql-snow .ql-fill) {
  fill: var(--ar-text-muted);
}

:deep(.ql-snow .ql-picker) {
  color: var(--ar-text-muted);
}

:deep(.ql-snow .ql-picker-options) {
  background: var(--ar-surface-raised);
  border-color: var(--ar-border-default);
}

:deep(.ql-snow button:hover .ql-stroke),
:deep(.ql-snow button.ql-active .ql-stroke) {
  stroke: var(--ar-action-primary-bg);
}

:deep(.ql-snow button:hover .ql-fill),
:deep(.ql-snow button.ql-active .ql-fill) {
  fill: var(--ar-action-primary-bg);
}
</style>
