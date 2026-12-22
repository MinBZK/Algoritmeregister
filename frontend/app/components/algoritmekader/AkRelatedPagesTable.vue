<template>
  <div class="ak-related-table">
    <div aria-live="polite" aria-atomic="true" class="visually-hidden">
      {{ pending ? 'Laden…' : '' }}
    </div>
    <AkTableToolbar
      v-if="pages && pages.length > 0 && (showFilters || exportEnabled)"
      v-model:search="search"
      v-model:selection="selection"
      :show-filters="showFilters"
      :filters="filterControls"
      :search-placeholder="`Zoek op ${noun.many}`"
      :result-count="filteredPages.length"
      :total-count="pages.length"
      :noun="noun"
      :exportable="exportEnabled"
      @export="exportCsv"
    />
    <ScrollableTableRegion
      v-if="filteredPages.length > 0"
      :label="titleColumnLabel"
    >
      <table>
        <caption class="visually-hidden">
          {{
            titleColumnLabel
          }}
        </caption>
        <colgroup>
          <col class="ak-related-table__col--title" />
          <col v-if="showWetgeving" class="ak-related-table__col--wet" />
          <col v-if="showColumn('rol')" class="ak-related-table__col--rol" />
          <col
            v-if="showColumn('levenscyclus')"
            class="ak-related-table__col--levenscyclus"
          />
          <col
            v-if="showColumn('onderwerp')"
            class="ak-related-table__col--onderwerp"
          />
        </colgroup>
        <thead>
          <tr>
            <th scope="col">{{ titleColumnLabel }}</th>
            <th v-for="column in dataColumns" :key="column.key" scope="col">
              <AkColumnFilter
                v-if="showFilters && optionsFor(column).length > 0"
                :label="column.label"
                :options="optionsFor(column)"
                :model-value="selection[column.key] ?? []"
                @update:model-value="
                  selection = { ...selection, [column.key]: $event }
                "
              />
              <template v-else>{{ column.label }}</template>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="page in filteredPages" :key="page.id">
            <td>
              <NuxtLink :to="toRoute(page.path)">{{ page.title }}</NuxtLink>
            </td>
            <td v-for="column in dataColumns" :key="column.key">
              {{ column.values(page).join('; ') }}
            </td>
          </tr>
        </tbody>
      </table>
    </ScrollableTableRegion>
    <p v-else-if="pages && pages.length > 0" class="ak-related-table__empty">
      Geen {{ noun.many }} gevonden met deze filters. Pas de filters aan, of
      kies hierboven ‘Alle filters wissen’.
    </p>
    <p v-else-if="!pending">
      Er zijn (nog) geen {{ noun.many }} in dit overzicht.
    </p>
  </div>
</template>

<script setup lang="ts">
import algoritmekaderService from '@/services/algoritmekader'
import type { AkRelatedPage } from '@/services/algoritmekader'
import ScrollableTableRegion from '@/components/algoritmekader/ScrollableTableRegion.vue'
import AkTableToolbar from '@/components/algoritmekader/AkTableToolbar.vue'
import AkColumnFilter from '@/components/algoritmekader/AkColumnFilter.vue'
import type { AkListBlockConfig } from '@/composables/useAkBodySegments'
import {
  buildCsv,
  csvFileName,
  downloadCsv,
  filterOptions,
  filterRows,
  type AkFilterColumn,
  type AkFilterSelection,
} from '@/composables/useAkTableFilter'

const props = withDefaults(
  defineProps<{ config: AkListBlockConfig; allowExport?: boolean }>(),
  { allowExport: false }
)

const localePath = useLocalePath()

const scope = computed(() => props.config.scope)

const { data: pages, pending } = algoritmekaderService.getRelatedPages({
  pageType: props.config.pageType,
  taxonomyType:
    scope.value?.kind === 'taxonomy' ? scope.value.taxonomyType : undefined,
  taxonomyValue:
    scope.value?.kind === 'taxonomy' ? scope.value.value : undefined,
  relationTargetPath:
    scope.value?.kind === 'relation' ? scope.value.targetPath : undefined,
})

const showColumn = (key: string) => !props.config.hiddenColumns.includes(key)
const showWetgeving = computed(
  () => props.config.pageType === 'VEREISTE' && showColumn('wetcode')
)
const showFilters = computed(() => props.config.filters ?? true)
const exportEnabled = computed(() => props.config.export ?? props.allowExport)

const dataColumns = computed<AkFilterColumn<AkRelatedPage>[]>(() =>
  [
    showWetgeving.value && {
      key: 'wetgeving',
      label: 'Wetgeving',
      values: (page: AkRelatedPage) => (page.wetgeving ? [page.wetgeving] : []),
    },
    showColumn('rol') && {
      key: 'rol',
      label: 'Rollen',
      values: (page: AkRelatedPage) => page.rol,
    },
    showColumn('levenscyclus') && {
      key: 'levenscyclus',
      label: 'Levenscyclus',
      values: (page: AkRelatedPage) => page.levenscyclus,
    },
    showColumn('onderwerp') && {
      key: 'onderwerp',
      label: 'Onderwerpen',
      values: (page: AkRelatedPage) => page.onderwerp,
    },
  ].filter((column): column is AkFilterColumn<AkRelatedPage> => !!column)
)

const filterControls = computed(() =>
  dataColumns.value.map((column) => ({
    key: column.key,
    label: column.label,
    options: filterOptions(pages.value ?? [], column),
  }))
)

const optionsFor = (column: AkFilterColumn<AkRelatedPage>) =>
  filterControls.value.find((control) => control.key === column.key)?.options ??
  []

const search = ref('')
const selection = ref<AkFilterSelection>({})

const filteredPages = computed(() =>
  filterRows(
    pages.value ?? [],
    dataColumns.value,
    selection.value,
    search.value,
    (page) => `${page.title} ${page.summary ?? ''} ${page.urn ?? ''}`
  )
)

const titleColumnLabel = computed(() => {
  switch (props.config.pageType) {
    case 'VEREISTE':
      return 'Vereisten'
    case 'MAATREGEL':
      return 'Maatregelen'
    case 'HULPMIDDEL':
      return 'Hulpmiddelen'
    default:
      return 'Titel'
  }
})
const NOUNS: Record<string, { one: string; many: string }> = {
  VEREISTE: { one: 'vereiste', many: 'vereisten' },
  MAATREGEL: { one: 'maatregel', many: 'maatregelen' },
  HULPMIDDEL: { one: 'hulpmiddel', many: 'hulpmiddelen' },
}
const noun = computed(
  () => NOUNS[props.config.pageType] ?? { one: 'pagina', many: 'pagina’s' }
)

const exportCsv = () => {
  const csv = buildCsv(
    [
      titleColumnLabel.value,
      ...dataColumns.value.map((column) => column.label),
    ],
    filteredPages.value.map((page) => [
      page.title,
      ...dataColumns.value.map((column) => column.values(page).join('; ')),
    ])
  )
  downloadCsv(csvFileName(noun.value.many), csv)
}

const toRoute = (path: string) =>
  localePath(path === '/index' ? '/algoritmekader' : `/algoritmekader${path}`)
</script>

<style scoped>
.ak-related-table {
  margin: 0 0 1.5em;
}

.ak-related-table table {
  display: table;
  width: 100%;
  min-width: 640px;
}

.ak-related-table th,
.ak-related-table td {
  overflow-wrap: break-word;
  word-break: normal;
  vertical-align: top;
}

.ak-related-table__col--title {
  width: 20em;
}

.ak-related-table__col--wet {
  width: 9em;
}

.ak-related-table__col--rol,
.ak-related-table__col--onderwerp {
  width: 11em;
}

.ak-related-table__col--levenscyclus {
  width: 13em;
}
</style>
