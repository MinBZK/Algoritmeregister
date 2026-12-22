<template>
  <div class="ar-tabs" role="tablist" :aria-label="label" @keydown="onKeydown">
    <button
      v-for="tab in tabs"
      :id="tabId(tab.value)"
      :key="tab.value"
      ref="tabButtons"
      class="ar-tab"
      type="button"
      role="tab"
      :aria-selected="tab.value === model"
      :aria-controls="panelId(tab.value)"
      :tabindex="tab.value === model ? 0 : -1"
      @click="model = tab.value"
    >
      {{ tab.label }}
    </button>
  </div>
  <!-- v-show, not v-if: switching tabs must not throw away scroll position or
       the editor's textarea. -->
  <div
    v-for="tab in tabs"
    v-show="tab.value === model"
    :id="panelId(tab.value)"
    :key="tab.value"
    role="tabpanel"
    :aria-labelledby="tabId(tab.value)"
    tabindex="0"
    class="ar-tabpanel"
  >
    <slot :name="tab.value" />
  </div>
</template>

<script setup lang="ts">
export interface TabItem {
  value: string
  label: string
}

const props = defineProps<{ tabs: TabItem[]; label: string }>()
const model = defineModel<string>({ required: true })

const tabButtons = useTemplateRef<HTMLButtonElement[]>('tabButtons')
const uid = useId()

const tabId = (value: string) => `${uid}-tab-${value}`
const panelId = (value: string) => `${uid}-panel-${value}`

/**
 * WAI-ARIA tabs pattern with automatic activation: arrow keys move between
 * tabs (wrapping), Home/End jump to the first/last one. Only the selected tab
 * is in the tab order, so Tab moves on into the panel.
 */
function onKeydown(event: KeyboardEvent) {
  const count = props.tabs.length
  const current = props.tabs.findIndex((tab) => tab.value === model.value)
  let next: number
  switch (event.key) {
    case 'ArrowRight':
      next = (current + 1) % count
      break
    case 'ArrowLeft':
      next = (current - 1 + count) % count
      break
    case 'Home':
      next = 0
      break
    case 'End':
      next = count - 1
      break
    default:
      return
  }
  event.preventDefault()
  const target = props.tabs[next]
  if (!target) return
  model.value = target.value
  nextTick(() => tabButtons.value?.[next]?.focus())
}
</script>

<style scoped>
.ar-tabpanel:focus-visible {
  outline: 3px solid var(--ar-focus-ring);
  outline-offset: 4px;
}
</style>
