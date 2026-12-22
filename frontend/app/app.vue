<template>
  <div>
    <ClientOnly><NuxtLoadingIndicator color="#007bc7" /></ClientOnly>
    <NuxtLayout>
      <NuxtPage />
    </NuxtLayout>
  </div>
</template>

<script setup lang="ts">
import { getAllContent } from '@/services/textLoader'

// The readiness probe renders /nl/gezond, which must not depend on the backend.
const routeName = String(useRoute().name ?? '').split('___')[0]

if (routeName !== 'gezond') {
  // Fetch supporting text during SSR to include in payload
  // useFetch with await ensures data is ready before page renders
  const { error } = await getAllContent()

  // Log errors in development
  if (import.meta.dev && error.value) {
    console.error('Failed to load supporting text:', error.value)
  }
}
</script>
