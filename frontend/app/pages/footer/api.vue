<template>
  <div
    v-internal-links
    class="margin-bottom-6"
    v-html="p('Footer: API.content')"
  />
</template>

<script setup lang="ts">
const { p } = useTextLoader()
useHead({ title: () => p('Footer: API.pageTitle') })
providePageTitle({
  title: 'Footer: API.pageTitle',
  labelType: 'text-loader-index',
})
</script>
