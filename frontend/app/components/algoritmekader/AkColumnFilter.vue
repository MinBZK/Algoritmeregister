<template>
  <div ref="root" class="ak-column-filter" @focusout="onFocusOut">
    <button
      ref="toggle"
      type="button"
      class="ak-column-filter__toggle"
      :class="{ 'ak-column-filter__toggle--active': modelValue.length > 0 }"
      :aria-expanded="open"
      :aria-controls="panelId"
      @click="open ? close(false) : show()"
      @keydown.escape="close(true)"
    >
      {{ label
      }}<template v-if="modelValue.length > 0">
        ({{ modelValue.length }})</template
      ><span class="visually-hidden">, filter</span>
      <NuxtIcon
        size="1em"
        name="mdi:chevron-down"
        :class="{ 'ak-column-filter__chevron--open': open }"
      />
    </button>
    <fieldset
      :id="panelId"
      ref="panel"
      popover="manual"
      class="ak-column-filter__panel"
      @keydown.escape.stop="close(true)"
    >
      <legend class="visually-hidden">Filter op {{ label }}</legend>
      <label
        v-for="option in options"
        :key="option"
        class="ak-column-filter__option"
      >
        <input
          type="checkbox"
          :value="option"
          :checked="modelValue.includes(option)"
          @change="toggleOption(option)"
        />
        {{ option }}
      </label>
      <button
        v-if="modelValue.length > 0"
        type="button"
        class="ak-column-filter__clear"
        @click="emit('update:modelValue', [])"
      >
        Wis selectie
      </button>
    </fieldset>
  </div>
</template>

<script setup lang="ts">
// The panel is a popover in the browser's top layer: the table sits in a
// horizontally scrolling region that would otherwise clip it. It stays right
// after its button in the DOM, so Tab moves from the button into the options.
const props = defineProps<{
  label: string
  options: string[]
  modelValue: string[]
}>()

const emit = defineEmits<(e: 'update:modelValue', value: string[]) => void>()

const panelId = `${useId()}-filter`
const open = ref(false)
const root = ref<HTMLElement>()
const toggle = ref<HTMLButtonElement>()
const panel = ref<HTMLElement>()

const toggleOption = (option: string) => {
  emit(
    'update:modelValue',
    props.modelValue.includes(option)
      ? props.modelValue.filter((value) => value !== option)
      : [...props.modelValue, option]
  )
}

function place() {
  if (!toggle.value || !panel.value) return
  const anchor = toggle.value.getBoundingClientRect()
  const width = panel.value.offsetWidth
  const left = Math.max(8, Math.min(anchor.left, window.innerWidth - width - 8))
  panel.value.style.top = `${anchor.bottom + 4}px`
  panel.value.style.left = `${left}px`
}

function show() {
  panel.value?.showPopover()
  open.value = true
  place()
  window.addEventListener('scroll', place, true)
  window.addEventListener('resize', place)
  document.addEventListener('pointerdown', onPointerDown, true)
}

function close(returnFocus: boolean) {
  if (!open.value) return
  open.value = false
  panel.value?.hidePopover()
  window.removeEventListener('scroll', place, true)
  window.removeEventListener('resize', place)
  document.removeEventListener('pointerdown', onPointerDown, true)
  if (returnFocus) toggle.value?.focus()
}

function onPointerDown(event: PointerEvent) {
  if (!root.value?.contains(event.target as Node)) close(false)
}

function onFocusOut(event: FocusEvent) {
  if (!root.value?.contains(event.relatedTarget as Node | null)) close(false)
}

onBeforeUnmount(() => close(false))
</script>

<style scoped lang="scss">
@use '/assets/styles/colors' as colors;

.ak-column-filter__toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.35em;
  margin: -0.25em -0.4em;
  padding: 0.25em 0.4em;
  border: 1px solid transparent;
  border-radius: 4px;
  background: none;
  color: inherit;
  font: inherit;
  font-weight: inherit;
  text-align: left;
  white-space: nowrap;
  cursor: pointer;
}

.ak-column-filter__toggle:hover,
.ak-column-filter__toggle[aria-expanded='true'] {
  border-color: colors.$primary-darker;
  background: colors.$white;
}

.ak-column-filter__toggle--active {
  background: colors.$tertiary;
}

.ak-column-filter__chevron--open {
  transform: rotate(180deg);
}

.ak-column-filter__panel {
  position: fixed;
  inset: auto;
  margin: 0;
  min-width: 14em;
  max-width: min(24em, calc(100vw - 16px));
  max-height: 20em;
  overflow-y: auto;
  padding: 0.5em 0.75em;
  border: 1px solid colors.$primary-darker;
  border-radius: 4px;
  background: colors.$white;
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.15);
  font-weight: normal;
}

.ak-column-filter__option {
  display: flex;
  align-items: flex-start;
  gap: 0.5em;
  padding: 0.3em 0;
  cursor: pointer;
}

.ak-column-filter__option input {
  margin-top: 0.3em;
}

.ak-column-filter__clear {
  margin-top: 0.4em;
  padding: 0;
  border: 0;
  background: none;
  color: colors.$primary-darker;
  text-decoration: underline;
  cursor: pointer;
}
</style>
