<template>
  <nav class="ak-mobile-nav" aria-label="Algoritmekader navigatie">
    <button
      ref="triggerRef"
      type="button"
      class="ak-mobile-nav__trigger"
      :aria-controls="open ? 'ak-mobile-nav-panel' : undefined"
      :aria-expanded="open ? 'true' : 'false'"
      @click="handleOpen"
    >
      <span aria-hidden="true">☰</span> Menu
    </button>

    <ModalShell
      id="ak-mobile-nav-panel"
      v-model="open"
      width="100%"
      height="100%"
      labelledby="ak-mobile-nav-title"
      :return-focus-to="triggerRef"
    >
      <div class="ak-mobile-nav__panel">
        <button
          v-if="drilled"
          type="button"
          class="ak-mobile-nav__back"
          @click="drillBack"
        >
          <span aria-hidden="true">←</span> Terug
        </button>

        <p
          id="ak-mobile-nav-title"
          ref="titleRef"
          class="ak-mobile-nav__title"
          tabindex="-1"
        >
          {{ drilled ? drilled.title : 'Algoritmekader' }}
        </p>

        <ul class="ak-mobile-nav__list">
          <li
            v-for="node in visibleNodes"
            :key="node.id"
            class="ak-mobile-nav__row"
          >
            <NuxtLink
              :to="toRoute(node.path)"
              class="ak-mobile-nav__link"
              :class="{ 'ak-mobile-nav__link--active': isActive(node) }"
              :aria-current="isActive(node) ? 'page' : undefined"
              @click="close"
              >{{ node.title }}</NuxtLink
            >
            <button
              v-if="!drilled && node.children.length > 0"
              type="button"
              class="ak-mobile-nav__drill"
              @click="drillInto(node)"
            >
              <span class="visually-hidden">Open {{ node.title }}</span>
            </button>
          </li>
        </ul>
      </div>
    </ModalShell>
  </nav>
</template>

<script setup lang="ts">
import type { AkTreeNode } from '@/composables/useAkTree'
import ModalShell from '@/components/ModalShell.vue'

const props = defineProps<{
  tree: AkTreeNode[]
  activePath: string
}>()

const localePath = useLocalePath()

const open = ref(false)
const drilled = ref<AkTreeNode | null>(null)
const triggerRef = ref<HTMLElement | null>(null)
const titleRef = ref<HTMLElement | null>(null)

const visibleNodes = computed(() => drilled.value?.children ?? props.tree)

// Lands the panel on the rubriek that contains the current page, same as
// the desktop tree's pre-expanded current section -- buildAkTree() already
// flags that node via isOpen.
const handleOpen = () => {
  drilled.value = props.tree.find((node) => node.isOpen) ?? null
  open.value = true
}

// drillInto/drillBack replace the whole visible list, including whichever
// button was just clicked -- without moving focus explicitly, the browser
// drops it to <body> once that button leaves the DOM (confirmed live: a
// keyboard/screen-reader user drilling in or back lost their position
// entirely, landing back at the top of the document). The title is the one
// element that survives both transitions, so it's the anchor to move focus
// to -- tabindex="-1" makes it programmatically focusable without adding an
// extra stop to normal Tab order.
const drillInto = (node: AkTreeNode) => {
  drilled.value = node
  nextTick(() => titleRef.value?.focus())
}

const drillBack = () => {
  drilled.value = null
  nextTick(() => titleRef.value?.focus())
}

const close = () => {
  open.value = false
}

const isActive = (node: AkTreeNode) => node.path === props.activePath

const toRoute = (path: string) =>
  localePath(path === '/index' ? '/algoritmekader' : `/algoritmekader${path}`)
</script>

<style scoped>
.ak-mobile-nav {
  display: none;
}

.ak-mobile-nav__trigger {
  display: none;
  align-items: center;
  gap: 0.4em;
  background: transparent;
  border: 1px solid currentColor;
  border-radius: 4px;
  padding: 0.5em 0.8em;
  cursor: pointer;
  margin-bottom: 1em;
}

.ak-mobile-nav__panel {
  min-height: 100%;
}

.ak-mobile-nav__back {
  background: transparent;
  border: none;
  cursor: pointer;
  padding: 0.5em 0;
  margin-bottom: 0.5em;
  font-weight: 600;
}

.ak-mobile-nav__title {
  font-size: 1.25em;
  font-weight: 700;
  margin: 0 0 0.75em;
}

.ak-mobile-nav__list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.ak-mobile-nav__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5em;
  border-bottom: 1px solid #e5e5e5;
}

.ak-mobile-nav__link {
  flex: 1 1 auto;
  display: block;
  padding: 0.75em 0;
  text-decoration: none;
}

.ak-mobile-nav__link--active {
  font-weight: 700;
}

.ak-mobile-nav__drill {
  flex: 0 0 auto;
  background: transparent;
  border: none;
  cursor: pointer;
  width: 1.5em;
  height: 1.5em;
  position: relative;
}

.ak-mobile-nav__drill::before {
  content: '';
  position: absolute;
  inset: 0;
  margin: auto;
  width: 0.5em;
  height: 0.5em;
  border-right: 2px solid currentColor;
  border-bottom: 2px solid currentColor;
  transform: rotate(-45deg);
}

@media only screen and (max-width: 64.99em) {
  .ak-mobile-nav {
    display: block;
  }

  .ak-mobile-nav__trigger {
    display: inline-flex;
  }
}
</style>
