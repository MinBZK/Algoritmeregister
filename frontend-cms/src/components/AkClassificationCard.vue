<template>
  <section
    class="ar-panel classification"
    aria-labelledby="classification-title"
  >
    <p id="classification-title" class="ar-panel__title">Classificatie</p>
    <p class="ar-field__hint">
      Bepaalt in welke tabellen deze pagina staat en wat daar in de kolommen en
      filters verschijnt. Na opslaan is dit direct zichtbaar op de site, ook
      zonder te publiceren.
    </p>

    <p v-if="loading" class="ar-field__hint">Bezig met laden…</p>
    <template v-else-if="classification">
      <v-autocomplete
        v-for="axis in classification.axes"
        :key="axis"
        v-model="selectedTerms[axis]"
        :items="termsByAxis[axis] ?? []"
        :label="AXIS_LABELS[axis] ?? axis"
        item-title="label"
        item-value="id"
        multiple
        chips
        closable-chips
        hide-details
        class="classification__field"
      />
      <v-autocomplete
        v-for="relationType in classification.relation_types"
        :key="relationType"
        v-model="selectedRelations[relationType]"
        :items="pagesOfType(relationType)"
        :label="`Hoort bij ${PAGE_TYPE_LABELS[relationType].toLowerCase()}`"
        item-title="label"
        item-value="id"
        multiple
        chips
        closable-chips
        hide-details
        class="classification__field"
      />

      <div class="classification__placement" aria-live="polite">
        <p class="ar-field__label">
          {{
            isPublished
              ? 'Deze pagina staat in:'
              : 'Na publiceren staat deze pagina in:'
          }}
        </p>
        <p v-if="tablesFailed" class="ar-field__hint">
          Kon niet nagaan in welke tabellen deze pagina staat.
        </p>
        <ul v-else class="classification__tables">
          <li v-for="table in placement" :key="tableKey(table)">
            <router-link
              :to="{ name: 'ak-page-edit', params: { pageId: table.page_id } }"
            >
              {{ table.page_title }}
            </router-link>
            <span class="ar-field__hint"> · {{ describeRule(table) }}</span>
          </li>
          <li v-if="placement.length === 0" class="ar-field__hint">
            Geen enkele tabel.
          </li>
        </ul>
        <p
          v-for="term in withoutTable"
          :key="`${term.taxonomy_type}-${term.slug}`"
          class="ar-field__hint"
        >
          Geen enkele {{ tableNoun }} toont
          {{ AXIS_LABELS[term.taxonomy_type] ?? term.taxonomy_type }} =
          {{ term.label }}.
        </p>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import {
  getClassification,
  getTables,
  getTaxonomy,
  updateRelations,
  updateTerms,
} from '@/services/ak-pages'
import { useSnackbarStore, SnackbarTheme } from '@/store/snackbar'
import {
  AXIS_LABELS,
  PAGE_TYPE_LABELS,
  labelsWithoutTable,
  tablesContaining,
} from '@/utils/ak-blocks'
import type {
  AkPageClassification,
  AkPageCmsTreeNode,
  AkTableItemType,
  AkTableLocation,
  AkTaxonomyTerm,
} from '@/types/ak'

const props = defineProps<{
  pageId: number
  pages: AkPageCmsTreeNode[]
  isPublished: boolean
}>()

const snackbar = useSnackbarStore()

const loading = ref(true)
const classification = ref<AkPageClassification | null>(null)
const terms = ref<AkTaxonomyTerm[]>([])
const selectedTerms = reactive<Record<string, number[]>>({})
const selectedRelations = reactive<Partial<Record<AkTableItemType, number[]>>>(
  {}
)

const tables = ref<AkTableLocation[]>([])
const tablesFailed = ref(false)

const selectedTermObjects = computed(() => {
  const selected = new Set(Object.values(selectedTerms).flat())
  return terms.value.filter((term) => selected.has(term.id))
})

const selectedRelationPaths = computed(() => {
  const selected = new Set(Object.values(selectedRelations).flat())
  return props.pages.filter((p) => selected.has(p.id)).map((p) => p.path)
})

const placement = computed(() =>
  classification.value
    ? tablesContaining(
        classification.value.page_type,
        selectedTermObjects.value,
        selectedRelationPaths.value,
        tables.value
      )
    : []
)

const withoutTable = computed(() =>
  classification.value && !tablesFailed.value
    ? labelsWithoutTable(
        classification.value.page_type,
        selectedTermObjects.value,
        tables.value
      )
    : []
)

const tableNoun = computed(() => {
  const type = classification.value?.page_type as AkTableItemType | undefined
  return type ? `${PAGE_TYPE_LABELS[type].toLowerCase()}tabel` : 'tabel'
})

const tableKey = (table: AkTableLocation) =>
  `${table.page_id}-${table.scope_kind}-${table.taxonomy_type}-${table.taxonomy_value}-${table.relation_target_path}`

function describeRule(table: AkTableLocation): string {
  const items = PAGE_TYPE_LABELS[table.page_type].toLowerCase()
  if (table.scope_kind === 'taxonomy' && table.taxonomy_type) {
    const label =
      terms.value.find(
        (t) =>
          t.taxonomy_type === table.taxonomy_type &&
          t.slug === table.taxonomy_value
      )?.label ?? table.taxonomy_value
    return `${items} met ${AXIS_LABELS[table.taxonomy_type] ?? table.taxonomy_type} = ${label}`
  }
  if (table.scope_kind === 'relation') return `gekoppelde ${items}`
  return `alle ${items}`
}

const termsByAxis = computed(() => {
  const grouped: Record<string, AkTaxonomyTerm[]> = {}
  for (const term of terms.value) {
    const group = grouped[term.taxonomy_type] ?? []
    group.push(term)
    grouped[term.taxonomy_type] = group
  }
  return grouped
})

const pagesOfType = (pageType: AkTableItemType) =>
  props.pages
    .filter((page) => page.page_type === pageType && page.id !== props.pageId)
    .map((page) => ({ id: page.id, label: page.title || page.slug }))
    .sort((a, b) => a.label.localeCompare(b.label, 'nl'))

function apply(result: AkPageClassification) {
  classification.value = result
  const assigned = new Set(result.term_ids)
  for (const axis of result.axes) {
    selectedTerms[axis] = (termsByAxis.value[axis] ?? [])
      .filter((term) => assigned.has(term.id))
      .map((term) => term.id)
  }
  for (const relationType of result.relation_types) {
    selectedRelations[relationType] = [
      ...(result.relations[relationType] ?? []),
    ]
  }
}

async function load() {
  loading.value = true
  try {
    const [classificationResponse, taxonomyResponse] = await Promise.all([
      getClassification(props.pageId),
      getTaxonomy(),
      loadTables(),
    ])
    terms.value = taxonomyResponse.data
    apply(classificationResponse.data)
  } catch {
    snackbar.add({
      message: 'De classificatie kon niet worden geladen.',
      theme: SnackbarTheme.error,
    })
  } finally {
    loading.value = false
  }
}

async function loadTables() {
  tablesFailed.value = false
  try {
    tables.value = (await getTables()).data
  } catch {
    tablesFailed.value = true
  }
}

// Saved by the Metadata tab's single "Opslaan" button; errors go to the caller.
async function save() {
  if (!classification.value) return
  let result = (
    await updateTerms(
      props.pageId,
      classification.value.axes.flatMap((axis) => selectedTerms[axis] ?? [])
    )
  ).data
  for (const relationType of classification.value.relation_types) {
    result = (
      await updateRelations(
        props.pageId,
        relationType,
        selectedRelations[relationType] ?? []
      )
    ).data
  }
  apply(result)
}

watch(() => props.pageId, load)
onMounted(load)

defineExpose({ save })
</script>

<style scoped>
.classification__placement {
  display: grid;
  gap: var(--ar-space-1);
}

.classification__tables {
  margin: 0;
  padding-left: var(--ar-space-5);
}

.classification {
  display: grid;
  gap: var(--ar-space-3);
  max-width: 38rem;
  margin-top: var(--ar-space-4);
}
</style>
