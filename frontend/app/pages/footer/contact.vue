<template>
  <div
    v-internal-links
    class="margin-bottom-6"
    v-html="p('Footer: Contact.content')"
  />
</template>

<script setup lang="ts">
const { p } = useTextLoader()
useHead({ title: () => p('Footer: Contact.pageTitle') })
providePageTitle({
  title: 'Footer: Contact.pageTitle',
  labelType: 'text-loader-index',
})
</script>
