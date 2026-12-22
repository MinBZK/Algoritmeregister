<template>
  <div ref="root" class="ar-switcher">
    <button
      ref="button"
      type="button"
      class="ar-switcher__button"
      aria-haspopup="true"
      :aria-expanded="open"
      :aria-controls="menuId"
      @click="toggle"
    >
      <span class="ar-switcher__kind">Beheer:</span>
      <span>{{ current.label }}</span>
      <ArIcon name="chevron-down" />
    </button>
    <div v-show="open" :id="menuId" class="ar-menu" @keydown="onMenuKeydown">
      <p class="ar-menu__heading">Wat wilt u beheren?</p>
      <router-link
        v-for="workspace in WORKSPACES"
        :key="workspace.key"
        ref="items"
        :to="workspace.to"
        class="ar-menu__item"
        :aria-current="workspace.key === current.key ? 'true' : 'false'"
        @click="close(false)"
      >
        <ArIcon :name="workspace.icon" />
        <span>
          <span class="ar-menu__label">{{ workspace.label }}</span>
          <span class="ar-menu__meta">
            {{ workspaceStore.summaries[workspace.key]?.meta ?? EMPTY_META }}
          </span>
        </span>
        <ArIcon name="check" class="ar-menu__check" />
      </router-link>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onClickOutside } from '@vueuse/core'
import ArIcon from '@/components/ui/ArIcon.vue'
import { useWorkspaceStore } from '@/store/workspace'
import {
  WORKSPACES,
  workspaceDefinition,
  workspaceForRoute,
} from '@/utils/workspaces'

const route = useRoute()
const workspaceStore = useWorkspaceStore()

const open = ref(false)
const root = useTemplateRef<HTMLElement>('root')
const button = useTemplateRef<HTMLButtonElement>('button')
const items = useTemplateRef<{ $el: HTMLElement }[]>('items')
const menuId = `${useId()}-menu`
// Keeps the meta line's height while its count is still loading.
const EMPTY_META = String.fromCharCode(160)

const current = computed(() =>
  workspaceDefinition(workspaceForRoute(route.name))
)

function focusItem(index: number) {
  const list = items.value ?? []
  const count = list.length
  if (count === 0) return
  list[(index + count) % count]?.$el.focus()
}

function toggle() {
  if (open.value) {
    close(false)
    return
  }
  open.value = true
  workspaceStore.loadMissing()
  nextTick(() =>
    focusItem(WORKSPACES.findIndex((w) => w.key === current.value.key))
  )
}

function close(returnFocus: boolean) {
  open.value = false
  if (returnFocus) button.value?.focus()
}

/** Escape closes and returns focus; arrow keys move through the options. */
function onMenuKeydown(event: KeyboardEvent) {
  const list = (items.value ?? []).map((item) => item.$el)
  const index = list.indexOf(document.activeElement as HTMLElement)
  switch (event.key) {
    case 'Escape':
      close(true)
      break
    case 'ArrowDown':
      focusItem(index + 1)
      break
    case 'ArrowUp':
      focusItem(index - 1)
      break
    case 'Home':
      focusItem(0)
      break
    case 'End':
      focusItem(list.length - 1)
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

<style scoped>
.ar-menu__item {
  text-decoration: none;
}

.ar-menu__label,
.ar-menu__meta {
  display: block;
}
</style>
