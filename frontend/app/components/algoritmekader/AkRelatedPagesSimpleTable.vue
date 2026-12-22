<template>
  <div class="ak-related-simple-table">
    <div aria-live="polite" aria-atomic="true" class="visually-hidden">
      {{ pending ? 'Laden…' : '' }}
    </div>
    <ScrollableTableRegion
      v-if="pages && pages.length > 0"
      :label="titleColumnLabel"
    >
      <table>
        <caption class="visually-hidden">
          {{
            titleColumnLabel
          }}
        </caption>
        <thead>
          <tr>
            <th scope="col">ID</th>
            <th scope="col">{{ titleColumnLabel }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="page in pages" :key="page.id">
            <td>{{ shortUrn(page.urn) }}</td>
            <td>
              <NuxtLink :to="toRoute(page.path)">{{ page.title }}</NuxtLink>
            </td>
          </tr>
        </tbody>
      </table>
    </ScrollableTableRegion>
    <p v-else-if="!pending">{{ emptyText }}</p>
  </div>
</template>

<script setup lang="ts">
import algoritmekaderService from '@/services/algoritmekader'
import ScrollableTableRegion from '@/components/algoritmekader/ScrollableTableRegion.vue'
import type { AkRelatedBlockConfig } from '@/composables/useAkBodySegments'

// Replaces a list_vereisten_on_maatregelen_page / list_maatregelen_on_
// hulpmiddelen_page macro placeholder (brok 3.4) -- the current page's own
// outgoing relations, resolved to display data. Passed via useAkBodySegments
// but pageId comes from the already-fetched page itself (the same "current
// page" this macro always describes), not from the placeholder.
const props = defineProps<{
  config: AkRelatedBlockConfig
  pageId: number
}>()

const localePath = useLocalePath()

const { data: pages, pending } = algoritmekaderService.getPageRelated(
  props.pageId,
  props.config.relationType
)

const titleColumnLabel = computed(() =>
  props.config.relationType === 'VEREISTE' ? 'Vereiste' : 'Maatregel'
)
const emptyText = computed(() =>
  props.config.relationType === 'VEREISTE'
    ? 'Geen vereisten beschikbaar voor deze maatregel.'
    : 'Geen maatregelen beschikbaar voor dit hulpmiddel.'
)

const shortUrn = (urn: string | null): string =>
  urn ? (urn.split(':').pop() ?? urn) : ''

const toRoute = (path: string) =>
  localePath(path === '/index' ? '/algoritmekader' : `/algoritmekader${path}`)
</script>

<style scoped>
.ak-related-simple-table {
  margin: 0 0 1.5em;
}
</style>
