<template>
  <div class="ak-glossary">
    <AkTableToolbar
      v-model:search="search"
      v-model:selection="selection"
      show-filters
      :filters="[]"
      search-placeholder="Zoek op begrip of uitleg"
      :result-count="filtered.length"
      :total-count="terms.length"
      :noun="{ one: 'begrip', many: 'begrippen' }"
      exportable
      @export="exportCsv"
    />
    <p v-if="terms.length > 0 && filtered.length === 0">
      Geen begrippen gevonden voor deze zoekterm. Pas de zoekterm aan.
    </p>
    <dl class="ak-glossary__list">
      <template v-for="entry in filtered" :key="entry.slug">
        <dt :id="entry.slug">{{ entry.term }}</dt>
        <dd>{{ entry.definition }}</dd>
      </template>
    </dl>
  </div>
</template>

<script setup lang="ts">
import type { AkGlossaryTerm } from '@/services/algoritmekader'
import AkTableToolbar from '@/components/algoritmekader/AkTableToolbar.vue'
import {
  buildCsv,
  csvFileName,
  downloadCsv,
  filterRows,
  type AkFilterSelection,
} from '@/composables/useAkTableFilter'

const props = defineProps<{ terms: AkGlossaryTerm[] }>()

const search = ref('')
const selection = ref<AkFilterSelection>({})
const filtered = computed(() =>
  filterRows(
    props.terms,
    [],
    selection.value,
    search.value,
    (entry) => `${entry.term} ${entry.definition}`
  )
)

const exportCsv = () =>
  downloadCsv(
    csvFileName('woordenlijst'),
    buildCsv(
      ['Begrip', 'Uitleg'],
      filtered.value.map((entry) => [entry.term, entry.definition])
    )
  )
</script>

<style scoped>
.ak-glossary {
  margin: 0 0 1.5em;
}

.ak-glossary__list {
  margin: 0;
}

.ak-glossary__list dt {
  margin-top: 1.5em;
  /* Load-bearing: the assistant's source citations link to #<slug> on this
     list, so the term must not land flush against the viewport edge. */
  scroll-margin-top: 1em;
}

.ak-glossary__list dd {
  margin: 0.25em 0 0;
}
</style>
