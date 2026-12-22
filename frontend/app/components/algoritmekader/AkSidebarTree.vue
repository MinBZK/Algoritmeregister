<template>
  <ul class="ak-sidebar-tree" :class="{ 'ak-sidebar-tree--nested': depth > 0 }">
    <li v-for="node in nodes" :key="node.id" class="ak-sidebar-item">
      <div class="ak-sidebar-row">
        <NuxtLink
          :to="toRoute(node.path)"
          class="ak-sidebar-link"
          :class="{ 'ak-sidebar-active': isActive(node) }"
          :aria-current="isActive(node) ? 'page' : undefined"
          >{{ node.title }}</NuxtLink
        >
        <button
          v-if="node.children.length > 0"
          type="button"
          class="ak-sidebar-toggle"
          :aria-expanded="isOpen(node) ? 'true' : 'false'"
          :aria-controls="isOpen(node) ? subtreeId(node) : undefined"
          @click="toggle(node)"
        >
          <span class="visually-hidden"
            >{{ isOpen(node) ? 'Inklappen' : 'Uitklappen' }}:
            {{ node.title }}</span
          >
        </button>
      </div>
      <AkSidebarTree
        v-if="node.children.length > 0 && isOpen(node)"
        :id="subtreeId(node)"
        :nodes="node.children"
        :active-path="activePath"
        :depth="depth + 1"
      />
    </li>
  </ul>
</template>

<script setup lang="ts">
import type { AkTreeNode } from '@/composables/useAkTree'

const props = withDefaults(
  defineProps<{
    nodes: AkTreeNode[]
    activePath: string
    depth?: number
  }>(),
  { depth: 0 }
)

const localePath = useLocalePath()

// Seeded from each node's computed default (buildAkTree already expanded
// the branch that contains the active page) and re-seeded on navigation.
// AkSidebarTree lives inside the shared algoritmekader.vue layout, which
// Nuxt does NOT remount when navigating client-side between two AK pages --
// without the watcher, this ref's initial value (whatever was open on the
// page where this component instance first mounted) would stick forever.
// Confirmed in a real browser: clicking an AK link from the home page left
// its own section collapsed in the sidebar even though the click correctly
// navigated -- aria-expanded stayed "false" indefinitely, not a timing
// issue toPass()-style retrying could paper over.
const openState = ref(
  new Map(props.nodes.map((node) => [node.id, node.isOpen]))
)

watch(
  () => props.activePath,
  () => {
    openState.value = new Map(props.nodes.map((node) => [node.id, node.isOpen]))
  }
)

const isOpen = (node: AkTreeNode) => openState.value.get(node.id) ?? false
const toggle = (node: AkTreeNode) => openState.value.set(node.id, !isOpen(node))

const isActive = (node: AkTreeNode) => node.path === props.activePath

const subtreeId = (node: AkTreeNode) => `ak-sidebar-subtree-${node.id}`

const toRoute = (path: string) =>
  localePath(path === '/index' ? '/algoritmekader' : `/algoritmekader${path}`)
</script>

<style scoped>
/* Mirrors the mkdocs reference layout: top-level rubrieken get breathing
   room + heavier weight; nested (expanded) children sit indented and
   lighter, with the toggle chevron trailing the link instead of a separate
   leading button. */
.ak-sidebar-tree {
  list-style: none;
  margin: 0;
  padding: 0;
}

.ak-sidebar-tree--nested {
  padding-left: 1em;
}

.ak-sidebar-item {
  margin: 0;
}

.ak-sidebar-tree:not(.ak-sidebar-tree--nested) > .ak-sidebar-item {
  margin-top: 1em;
}

.ak-sidebar-tree--nested > .ak-sidebar-item {
  margin-top: 0.4em;
}

.ak-sidebar-row {
  display: flex;
  align-items: center;
  gap: 0.5em;
}

.ak-sidebar-link {
  flex: 1 1 auto;
  text-decoration: none;
}

.ak-sidebar-tree:not(.ak-sidebar-tree--nested)
  > .ak-sidebar-item
  > .ak-sidebar-row
  > .ak-sidebar-link {
  font-weight: 600;
}

.ak-sidebar-toggle {
  flex: 0 0 auto;
  width: 1.5em;
  height: 1.5em;
  background: transparent;
  border: none;
  cursor: pointer;
  position: relative;
  transform: rotate(0deg);
  transition: transform 0.15s ease;
}

.ak-sidebar-toggle::before {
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

.ak-sidebar-toggle[aria-expanded='true'] {
  transform: rotate(90deg);
}

/* Active page: aria-current already tells assistive tech; bold + a leading
   border are the non-color signals for sighted users who can't rely on the
   accent color alone (C1-criterium: niet-alleen-met-kleur). */
.ak-sidebar-active {
  font-weight: 700;
  border-left: 3px solid currentColor;
  padding-left: 0.5em;
  margin-left: -0.5em;
}
</style>
