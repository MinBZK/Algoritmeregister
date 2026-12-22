<template>
  <dialog
    v-if="modelValue"
    open
    class="modal-background"
    aria-modal="true"
    :aria-labelledby="labelledby"
    @click.self="$emit('update:modelValue', false)"
  >
    <div ref="modalView" class="modal-view">
      <button
        ref="closeButton"
        class="close-button"
        :aria-label="t('closeSubjectTile')"
        @click="$emit('update:modelValue', false)"
      >
        <NuxtIcon name="mdi:close-thick" />
      </button>
      <slot />
    </div>
  </dialog>
</template>

<script setup lang="ts">
const { t } = useI18n()

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    height?: string
    width?: string
    maxHeight?: string
    // id of the element (e.g. the modal's heading) that names the dialog.
    labelledby?: string
    // Element to return focus to on close (e.g. the button that opened this
    // modal). Optional so existing callers keep their current behavior.
    // Plain element, not a Ref: Vue auto-unwraps top-level refs used in
    // template expressions, so a `:return-focus-to="someRef"` binding
    // hands this component the unwrapped value, not the ref object.
    returnFocusTo?: HTMLElement | null
  }>(),
  {
    width: 'auto',
    height: 'auto',
    maxHeight: 'auto',
    labelledby: undefined,
    returnFocusTo: undefined,
  }
)

const emit =
  defineEmits<(e: 'update:modelValue', modelValue: boolean) => void>()
const closeButton = ref<HTMLElement | null>(null)
const modalView = ref<HTMLElement | null>(null)

// Wraps Tab/Shift+Tab within the modal's own content so tabbing off the
// last (first) focusable element cycles back to the first (last) instead
// of leaving the modal for whatever the browser's overall tab order holds
// next (in dev, that's the Nuxt DevTools iframe; in production it could be
// nothing focusable at all, dropping focus out of the app entirely).
const trapTab = (event: KeyboardEvent) => {
  if (event.key !== 'Tab' || !modalView.value) return
  const focusable = Array.from(
    modalView.value.querySelectorAll<HTMLElement>(
      'button, a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
    )
  ).filter((el) => el.offsetParent !== null)
  const first = focusable[0]
  const last = focusable[focusable.length - 1]
  if (!first || !last) return
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

onMounted(() => {
  const keyListener = (event: KeyboardEvent) => {
    if (!props.modelValue) return
    if (event.key === 'Escape') {
      emit('update:modelValue', false)
    } else if (event.key === 'Tab') {
      trapTab(event)
    }
  }
  window.addEventListener('keydown', keyListener)
  onBeforeUnmount(() => {
    window.removeEventListener('keydown', keyListener)
  })
})

const neutralisedTabIndexes = new Map<HTMLElement, string | null>()
const inertedElements: HTMLElement[] = []

const setBackgroundInert = (modalEl: HTMLElement | null) => {
  if (!modalEl) return
  let node: HTMLElement = modalEl
  while (node.parentElement) {
    const parent: HTMLElement = node.parentElement
    for (const child of Array.from(parent.children)) {
      if (child === node || !(child instanceof HTMLElement)) continue
      if (child.hasAttribute('inert')) continue
      child.setAttribute('inert', '')
      inertedElements.push(child)
    }
    if (parent === document.body) break
    node = parent
  }
}

const releaseBackgroundInert = () => {
  inertedElements.forEach((el) => el.removeAttribute('inert'))
  inertedElements.length = 0
}

watch(
  () => props.modelValue,
  (modelValue) => {
    nextTick(() => {
      if (modelValue) {
        // Scoped by containment (not by a hardcoded list of class names) so
        // any modal's own slot content stays tabbable regardless of what
        // classes its interactive elements happen to use.
        const focusableElements = Array.from(
          document.querySelectorAll<HTMLElement>(
            'button, a, input, select, textarea, [tabindex]:not([tabindex="-1"])'
          )
        ).filter((el) => !modalView.value?.contains(el))

        neutralisedTabIndexes.clear()
        focusableElements.forEach((el) => {
          neutralisedTabIndexes.set(el, el.getAttribute('tabindex'))
          el.setAttribute('tabindex', '-1')
        })

        // `.modal-view`'s parent is the `.modal-background` dialog itself.
        setBackgroundInert(modalView.value?.parentElement ?? null)

        closeButton.value?.focus()
        document.body.style.overflow = 'hidden'
      } else {
        document.body.style.overflow = ''
        releaseBackgroundInert()
        neutralisedTabIndexes.forEach((original, el) => {
          if (original === null) el.removeAttribute('tabindex')
          else el.setAttribute('tabindex', original)
        })
        neutralisedTabIndexes.clear()
        props.returnFocusTo?.focus()
      }
    })
  }
)

onBeforeUnmount(() => {
  document.body.style.overflow = ''
  // A modal torn down while still open (route change, v-if on the parent)
  // would otherwise leave the page inert and untabbable for good.
  releaseBackgroundInert()
  neutralisedTabIndexes.forEach((original, el) => {
    if (original === null) el.removeAttribute('tabindex')
    else el.setAttribute('tabindex', original)
  })
  neutralisedTabIndexes.clear()
})
</script>

<style scoped lang="scss">
@use '/assets/styles/colors' as colors;

.modal-background {
  position: fixed;
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  max-width: none;
  max-height: none;
  margin: 0;
  color: inherit;
  background-color: rgba(0, 0, 0, 0.5);
  z-index: 10;
  padding: 1em;
  border: 10em;

  display: flex;
  justify-content: center;
  align-items: center;
}

.modal-view {
  position: relative;
  padding: 0.8em;
  background-color: colors.$tertiary;
  border: 10px white solid;
  border-radius: 8px;
  overflow-y: auto;
  width: v-bind('width');
  height: v-bind('height');
  max-height: v-bind('maxHeight');
}

.close-button {
  background: none;
  border: none;
  color: var(--primary-darker, #154273);
  cursor: pointer;
  font-size: 1em;
  position: absolute;
  right: 10px;
  top: 10px;
}
</style>
