<template>
  <section class="scrollable-table-region" :aria-label="label" tabindex="0">
    <slot />
  </section>
</template>

<script setup lang="ts">
// WAI-ARIA APG "scrolling region" pattern: the element that owns the
// horizontal overflow also carries tabindex + role/aria-label, so a
// keyboard user can reach it and a screen reader announces it as a
// named region with more content off-screen (WCAG 1.3.1 / 2.1.1-adjacent
// robustness). Shared by AkRelatedPagesTable and AkRelatedPagesSimpleTable
// instead of each duplicating these three bindings by hand.
defineProps<{ label: string }>()
</script>

<style scoped>
.scrollable-table-region {
  overflow-x: auto;
}
</style>
