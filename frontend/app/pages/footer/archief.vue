<template>
  <div
    v-internal-links
    class="margin-bottom-6"
    v-html="p('Footer: Archief.content')"
  />
</template>

<script setup lang="ts">
const { p } = useTextLoader()
useHead({ title: () => p('Footer: Archief.pageTitle') })
providePageTitle({
  title: 'Footer: Archief.pageTitle',
  labelType: 'text-loader-index',
})
</script>
