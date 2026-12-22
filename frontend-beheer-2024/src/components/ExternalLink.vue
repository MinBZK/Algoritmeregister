<template>
  <a :href="href" target="_blank" class="is-external-link-icon">
    <slot />
    <span class="sr-only">(opent in nieuw tabblad)</span>
  </a>
</template>

<script setup lang="ts">
defineProps<{ href: string }>()
</script>
