<template>
  <div class="ak-table-toolbar">
    <div v-if="showFilters" class="ak-table-toolbar__filters" role="search">
      <div class="ak-table-toolbar__field">
        <label :for="`${id}-search`" class="ak-table-toolbar__label"
          >Zoeken</label
        >
        <input
          :id="`${id}-search`"
          ref="searchInput"
          type="search"
          class="ak-table-toolbar__search"
          :placeholder="searchPlaceholder"
          :value="search"
          @input="
            emit('update:search', ($event.target as HTMLInputElement).value)
          "
        />
      </div>
    </div>

    <div
      v-if="showFilters && active.length > 0"
      class="ak-table-toolbar__active"
    >
      <p :id="`${id}-active`" class="ak-table-toolbar__active-title">
        Actieve filters:
      </p>
      <ul :aria-labelledby="`${id}-active`" class="ak-table-toolbar__chips">
        <li v-for="(filter, index) in active" :key="chipKey(filter)">
          <button
            :ref="(el) => setChipRef(el, index)"
            type="button"
            class="ak-table-toolbar__chip"
            @click="removeFilter(filter, index)"
          >
            {{ filter.label }}: {{ filter.value
            }}<span class="visually-hidden"> verwijderen</span>
          </button>
        </li>
      </ul>
      <button
        ref="clearButton"
        type="button"
        class="ak-table-toolbar__clear"
        @click="clearAll"
      >
        Alle filters wissen
      </button>
    </div>

    <div class="ak-table-toolbar__summary">
      <p>
        <template v-if="active.length > 0">
          {{ resultCount === 1 ? 'Er is' : 'Er zijn' }}
          <strong>{{ resultCount }}</strong> van de {{ totalCount }}
          {{ resultsWord(totalCount) }} gevonden
        </template>
        <template v-else>
          {{ totalCount === 1 ? 'Er is' : 'Er zijn' }}
          <strong>{{ totalCount }}</strong>
          {{ resultsWord(totalCount) }} gevonden
        </template>
      </p>
      <button
        v-if="exportable"
        type="button"
        class="button button--secondary ak-table-toolbar__export"
        :disabled="resultCount === 0"
        @click="emit('export')"
      >
        <span class="button__label">Exporteer {{ noun.many }} (CSV)</span>
      </button>
    </div>
    <div class="visually-hidden" aria-live="polite" aria-atomic="true">
      {{ announcement }}
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  SEARCH_FILTER_KEY,
  activeFilters,
  type AkActiveFilter,
  type AkFilterSelection,
} from '@/composables/useAkTableFilter'

const props = withDefaults(
  defineProps<{
    showFilters: boolean
    filters: { key: string; label: string; options: string[] }[]
    search: string
    selection: AkFilterSelection
    searchPlaceholder: string
    resultCount: number
    totalCount: number
    noun: { one: string; many: string }
    exportable?: boolean
  }>(),
  { exportable: false }
)

const emit = defineEmits<{
  'update:search': [value: string]
  'update:selection': [value: AkFilterSelection]
  export: []
}>()

const id = useId()
const searchInput = ref<HTMLInputElement>()
const clearButton = ref<HTMLButtonElement>()
const chipRefs: HTMLButtonElement[] = []

const active = computed(() =>
  activeFilters(props.filters, props.selection, props.search)
)

const chipKey = (filter: AkActiveFilter) => `${filter.key}:${filter.value}`

const setChipRef = (el: unknown, index: number) => {
  if (el instanceof HTMLButtonElement) chipRefs[index] = el
}

const setFilter = (key: string, values: string[]) =>
  emit('update:selection', { ...props.selection, [key]: values })

const focusSearch = () => searchInput.value?.focus()

async function removeFilter(filter: AkActiveFilter, index: number) {
  if (filter.key === SEARCH_FILTER_KEY) {
    emit('update:search', '')
  } else {
    setFilter(
      filter.key,
      (props.selection[filter.key] ?? []).filter(
        (value) => value !== filter.value
      )
    )
  }
  chipRefs.length = 0
  await nextTick()
  const next = chipRefs[Math.min(index, active.value.length - 1)]
  if (next) next.focus()
  else focusSearch()
}

function clearAll() {
  emit('update:search', '')
  emit('update:selection', {})
  nextTick(focusSearch)
}

// A sentence for screen readers, announced once typing or ticking pauses
// rather than on every keystroke.
const resultsWord = (count: number) =>
  count === 1 ? 'resultaat' : 'resultaten'

const summaryText = computed(() =>
  active.value.length > 0
    ? `${props.resultCount} van de ${props.totalCount} ${resultsWord(props.totalCount)} gevonden, gefilterd op ` +
      active.value.map((f) => `${f.label}: ${f.value}`).join(', ')
    : `${props.totalCount} ${resultsWord(props.totalCount)} gevonden`
)
const announcement = ref('')
let announceTimer: ReturnType<typeof setTimeout> | undefined
watch(summaryText, (text) => {
  clearTimeout(announceTimer)
  announceTimer = setTimeout(() => (announcement.value = text), 500)
})
onBeforeUnmount(() => clearTimeout(announceTimer))
</script>

<style scoped lang="scss">
@use '/assets/styles/colors' as colors;

.ak-table-toolbar__filters {
  padding: 1em 1.5em 1.25em;
  border-radius: 8px;
  background: colors.$tertiary;
}

.ak-table-toolbar__field {
  display: flex;
  flex-direction: column;
  gap: 0.4em;
}

.ak-table-toolbar__label {
  font-weight: bold;
  color: colors.$primary-darker;
}

.ak-table-toolbar__search {
  min-height: 2.75em;
  padding: 0.4em 0.75em;
  border: 1px solid colors.$primary-darker;
  border-radius: 4px;
  background: colors.$white;
}

.ak-table-toolbar__active {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5em 0.75em;
  margin: 1em 0 0;
}

.ak-table-toolbar__active-title {
  margin: 0;
  font-weight: bold;
}

.ak-table-toolbar__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5em;
  margin: 0;
  padding: 0;
  list-style: none;
}

.ak-table-toolbar__chip {
  display: inline-flex;
  align-items: center;
  gap: 0.4em;
  min-height: 2.25em;
  padding: 0.2em 0.75em;
  border: 1px solid colors.$primary-darker;
  border-radius: 999px;
  background: colors.$white;
  color: colors.$primary-darker;
  cursor: pointer;
}

.ak-table-toolbar__chip:hover {
  background: colors.$tertiary;
}

.ak-table-toolbar__chip::after {
  content: '×' / '';
  font-size: 1.2em;
  line-height: 1;
}

.ak-table-toolbar__clear {
  padding: 0;
  border: 0;
  background: none;
  color: colors.$primary-darker;
  text-decoration: underline;
  cursor: pointer;
}

.ak-table-toolbar__summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 1em 2em;
  margin: 1em 0;
}

.ak-table-toolbar__summary p {
  margin: 0;
}

.ak-table-toolbar__export {
  margin: 0;
}
</style>
