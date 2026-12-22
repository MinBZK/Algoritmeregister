<template>
  <!-- keydown.stop: PrimeVue's tree handles Enter/Space/arrows on the whole
       node, which would otherwise also select or collapse the row. -->
  <span ref="root" class="ar-rowmenu" @keydown.stop>
    <button
      ref="button"
      type="button"
      class="ar-iconbutton"
      :aria-label="label"
      aria-haspopup="true"
      :aria-expanded="open"
      :aria-controls="menuId"
      :disabled="disabled"
      @click.stop="toggle"
    >
      <ArIcon name="dots" />
    </button>
    <div
      v-show="open"
      :id="menuId"
      class="ar-menu"
      @keydown="onKeydown"
      @click.stop
    >
      <button
        v-for="item in items"
        :key="item.label"
        ref="entries"
        type="button"
        class="ar-menu__item"
        :class="{ 'ar-menu__item--danger': item.danger }"
        @click="choose(item)"
      >
        <span class="ar-menu__label">{{ item.label }}</span>
      </button>
    </div>
  </span>
</template>

<script setup lang="ts">
import { onClickOutside } from '@vueuse/core'
import ArIcon from './ArIcon.vue'

export interface RowMenuItem {
  label: string
  danger?: boolean
  action: () => void
}

defineProps<{ label: string; items: RowMenuItem[]; disabled?: boolean }>()

const open = ref(false)
const root = useTemplateRef<HTMLElement>('root')
const button = useTemplateRef<HTMLButtonElement>('button')
const entries = useTemplateRef<HTMLButtonElement[]>('entries')
const menuId = `${useId()}-rowmenu`

function focusEntry(index: number) {
  const list = entries.value ?? []
  if (list.length === 0) return
  list[(index + list.length) % list.length]?.focus()
}

function toggle() {
  open.value = !open.value
  if (open.value) nextTick(() => focusEntry(0))
}

function close(returnFocus: boolean) {
  open.value = false
  if (returnFocus) button.value?.focus()
}

function choose(item: RowMenuItem) {
  close(true)
  item.action()
}

function onKeydown(event: KeyboardEvent) {
  const list = entries.value ?? []
  const index = list.indexOf(document.activeElement as HTMLButtonElement)
  switch (event.key) {
    case 'Escape':
      close(true)
      break
    case 'ArrowDown':
      focusEntry(index + 1)
      break
    case 'ArrowUp':
      focusEntry(index - 1)
      break
    case 'Tab':
      close(false)
      return
    default:
      return
  }
  event.preventDefault()
}

onClickOutside(root, () => {
  if (open.value) close(false)
})
</script>
