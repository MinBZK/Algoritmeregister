<template>
  <div
    v-internal-links
    class="margin-bottom-6"
    v-html="p('Footer: Soevereiniteit.content')"
  />
</template>

<script setup lang="ts">
const { p } = useTextLoader()
useHead({ title: p('Footer: Soevereiniteit.pageTitle') })
providePageTitle({
  title: 'Footer: Soevereiniteit.pageTitle',
  labelType: 'text-loader-index',
})
</script>
