<template>
  <ol class="ak-toc-list" :class="{ 'ak-toc-list--nested': depth > 0 }">
    <li v-for="item in items" :key="item.id" class="ak-toc-item">
      <a :href="`#${item.id}`" class="ak-toc-link">{{ item.text }}</a>
      <AkToc
        v-if="item.children.length > 0"
        :items="item.children"
        :depth="depth + 1"
      />
    </li>
  </ol>
</template>

<script setup lang="ts">
import type { AkTocNode } from '@/composables/useAkToc'

// A TOC shows the full heading structure at once -- unlike AkSidebarTree.vue,
// there's no expand/collapse state: it's a short, flat-ish in-page overview,
// not a multi-level site tree.
withDefaults(
  defineProps<{
    items: AkTocNode[]
    depth?: number
  }>(),
  { depth: 0 }
)
</script>

<style scoped>
.ak-toc-list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.ak-toc-list--nested {
  padding-left: 1em;
}

.ak-toc-item {
  margin: 0.4em 0 0;
}

.ak-toc-list:not(.ak-toc-list--nested) > .ak-toc-item:first-child {
  margin-top: 0;
}

.ak-toc-link {
  text-decoration: none;
}

.ak-toc-link:hover {
  text-decoration: underline;
}
</style>
