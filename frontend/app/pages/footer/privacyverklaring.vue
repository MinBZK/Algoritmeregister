<template>
  <div
    v-internal-links
    class="margin-bottom-6"
    v-html="p('Footer: Privacyverklaring.content')"
  />
</template>

<script setup lang="ts">
const { p } = useTextLoader()
useHead({ title: () => p('Footer: Privacyverklaring.pageTitle') })
providePageTitle({
  title: 'Footer: Privacyverklaring.pageTitle',
  labelType: 'text-loader-index',
})
</script>
