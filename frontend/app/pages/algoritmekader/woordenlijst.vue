<template>
  <div></div>
</template>

<script setup lang="ts">
import algoritmekaderService from '@/services/algoritmekader'

// The stable address of the woordenlijst, which assistant citations link to.
// It forwards to whichever page holds the woordenlijst block, so editors can
// move that page. 302, not 301: browsers keep a 301 forever, and the target
// can change. Query (bronpassage) and anchor are kept; the browser carries
// the fragment over a server-side redirect itself.
const route = useRoute()
const localePath = useLocalePath()

const { data, error } = await algoritmekaderService.getGlossaryPage()
if (error.value || !data.value) {
  throw createError({
    statusCode: error.value?.statusCode === 404 ? 404 : 503,
    fatal: true,
  })
}

await navigateTo(
  {
    path: localePath(`/algoritmekader${data.value.path}`),
    query: route.query,
    hash: route.hash,
  },
  { redirectCode: 302, replace: true }
)
</script>
