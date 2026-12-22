<template>
  <AkRelatedPagesTable
    v-if="segment.type === 'list-block'"
    :config="segment.config"
    :allow-export="allowExport"
  />
  <AkRelatedPagesSimpleTable
    v-else-if="segment.type === 'related-block'"
    :config="segment.config"
    :page-id="pageId"
  />
  <AkGlossaryBlock v-else-if="segment.type === 'glossary-block'" />
  <AkPageTags
    v-else-if="segment.type === 'tags-block'"
    :tags="tags"
    :variant="segment.variant"
  />
</template>

<script setup lang="ts">
import type { AkPageTags as AkPageTagsData } from '@/services/algoritmekader'
import type { AkBlockSegment } from '@/composables/useAkBodySegments'
import AkRelatedPagesTable from '@/components/algoritmekader/AkRelatedPagesTable.vue'
import AkRelatedPagesSimpleTable from '@/components/algoritmekader/AkRelatedPagesSimpleTable.vue'
import AkPageTags from '@/components/algoritmekader/AkPageTags.vue'
import AkGlossaryBlock from '@/components/algoritmekader/AkGlossaryBlock.vue'

defineProps<{
  segment: AkBlockSegment
  pageId: number
  tags: AkPageTagsData
  allowExport: boolean
}>()
</script>
