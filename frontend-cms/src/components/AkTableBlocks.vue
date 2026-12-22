<template>
  <section class="ar-panel table-blocks" aria-labelledby="table-blocks-title">
    <div class="table-blocks__head">
      <p id="table-blocks-title" class="ar-panel__title">
        Tabellen in deze tekst
      </p>
      <button
        type="button"
        class="ar-button ar-button--secondary ar-button--sm"
        @click="openNew"
      >
        Tabel invoegen
      </button>
    </div>
    <p v-if="blocks.length === 0" class="ar-field__hint">
      Deze pagina heeft nog geen tabel of woordenlijst.
    </p>
    <ul v-else class="table-blocks__list">
      <li v-for="(block, index) in blocks" :key="`${block.start}-${index}`">
        <div class="table-blocks__block">
          <span :class="{ 'table-blocks__invalid': block.kind === 'invalid' }">
            {{ describeTableBlock(block, pageAllowsExport, termLabel) }}
          </span>
          <span class="table-blocks__actions">
            <button
              type="button"
              class="ar-button ar-button--ghost ar-button--sm"
              @click="openEdit(index)"
            >
              {{ block.kind === 'invalid' ? 'Herstellen' : 'Bewerken' }}
            </button>
            <button
              type="button"
              class="ar-button ar-button--ghost ar-button--sm"
              @click="remove(index)"
            >
              Verwijderen
            </button>
          </span>
        </div>

        <p v-if="block.kind === 'glossary'" class="ar-field__hint">
          De begrippen beheert u onder
          <router-link :to="{ name: 'ak-glossary' }">Woordenlijst</router-link>;
          een wijziging staat daar meteen op de site.
        </p>
        <div
          v-else-if="block.kind === 'list' || block.kind === 'related'"
          class="table-blocks__rows"
        >
          <div class="table-blocks__rows-head">
            <button
              type="button"
              class="table-blocks__toggle"
              :aria-expanded="openKeys.has(rowsKey(block))"
              :aria-controls="`table-rows-${index}`"
              @click="toggleRows(block)"
            >
              <ArIcon
                name="chevron-right"
                :class="{
                  'table-blocks__chevron--open': openKeys.has(rowsKey(block)),
                }"
              />
              {{ openKeys.has(rowsKey(block)) ? 'Verberg' : 'Toon' }} de rijen
              <template v-if="loadedRows(block)">
                ({{ loadedRows(block)!.length }})
              </template>
            </button>
            <router-link
              v-if="
                block.kind === 'list' && newItemParentId(block.config.pageType)
              "
              class="ar-button ar-button--ghost ar-button--sm"
              :to="{
                name: 'ak-pages',
                query: {
                  nieuwOnder: String(newItemParentId(block.config.pageType)),
                },
              }"
            >
              <ArIcon name="plus" />
              {{ ITEM_LABELS[block.config.pageType].newItem }} toevoegen
            </router-link>
          </div>

          <div
            v-if="openKeys.has(rowsKey(block))"
            :id="`table-rows-${index}`"
            class="table-blocks__rows-body"
          >
            <p v-if="block.kind === 'list'" class="ar-field__hint">
              Elke rij is een eigen pagina. Wat er in de kolommen staat, wijzigt
              u op die pagina onder Metadata; dat is meteen te zien in elke
              tabel waar die pagina in staat. Alleen gepubliceerde pagina's
              staan in de tabel.
            </p>
            <p v-else class="ar-field__hint">
              Deze rijen zijn de koppelingen van deze pagina zelf.
              <button
                type="button"
                class="table-blocks__link"
                @click="emit('show-metadata')"
              >
                Wijzig ze onder Metadata van deze pagina.
              </button>
            </p>

            <p
              v-if="rowsByKey[rowsKey(block)] === 'loading'"
              class="ar-field__hint"
            >
              Bezig met laden…
            </p>
            <p
              v-else-if="rowsByKey[rowsKey(block)] === 'error'"
              class="ar-field__hint"
            >
              De rijen konden niet worden geladen.
            </p>
            <p
              v-else-if="loadedRows(block)?.length === 0"
              class="ar-field__hint"
            >
              Deze tabel is nu leeg.
            </p>
            <ul v-else class="table-blocks__items">
              <li v-for="row in loadedRows(block)" :key="row.id">
                <span class="table-blocks__item-text">
                  <span>{{ row.title }}</span>
                  <span class="table-blocks__item-meta">{{
                    rowMeta(row)
                  }}</span>
                </span>
                <router-link
                  class="ar-button ar-button--ghost ar-button--sm"
                  :to="{
                    name: 'ak-page-edit',
                    params: { pageId: row.id },
                    query: { tab: 'metadata' },
                  }"
                >
                  Metadata bewerken
                  <span class="ar-visually-hidden">{{ row.title }}</span>
                </router-link>
              </li>
            </ul>
          </div>
        </div>
      </li>
    </ul>
  </section>

  <v-dialog v-model="dialogOpen" width="640" scrollable>
    <v-card>
      <v-card-title>
        {{ editingIndex === null ? 'Tabel invoegen' : 'Tabel bewerken' }}
      </v-card-title>
      <v-card-text>
        <v-select
          v-model="form.kind"
          :items="kindOptions"
          label="Soort tabel"
          item-title="label"
          item-value="value"
        />

        <template v-if="form.kind === 'list'">
          <v-select
            v-model="form.pageType"
            :items="pageTypeOptions"
            label="Toon"
            item-title="label"
            item-value="value"
          />
          <v-select
            v-model="form.scopeKind"
            :items="scopeOptions"
            label="Beperken tot"
            item-title="label"
            item-value="value"
          />
          <template v-if="form.scopeKind === 'taxonomy'">
            <v-select
              v-model="form.scopeAxis"
              :items="scopeAxisOptions"
              label="Kenmerk"
              item-title="label"
              item-value="value"
              @update:model-value="form.scopeValue = ''"
            />
            <v-autocomplete
              v-model="form.scopeValue"
              :items="scopeTermOptions"
              label="Waarde"
              item-title="label"
              item-value="slug"
            />
          </template>
          <v-autocomplete
            v-else-if="form.scopeKind === 'relation'"
            v-model="form.scopeTargetPath"
            :items="relationTargetOptions"
            label="Gekoppeld aan pagina"
            item-title="label"
            item-value="path"
          />

          <fieldset class="dialog-fieldset">
            <legend class="ar-field__label">Kolommen tonen</legend>
            <label
              v-for="column in availableColumns"
              :key="column"
              class="ar-check"
            >
              <input
                v-model="form.visibleColumns"
                type="checkbox"
                :value="column"
              />
              {{ COLUMN_LABELS[column] }}
            </label>
          </fieldset>

          <fieldset class="dialog-fieldset">
            <legend class="ar-field__label">Voor de bezoeker</legend>
            <label class="ar-check">
              <input v-model="form.filters" type="checkbox" />
              Zoekveld en filters tonen
            </label>
            <label class="ar-check">
              <input v-model="form.exportCsv" type="checkbox" />
              Downloaden als CSV aanbieden
            </label>
          </fieldset>
        </template>

        <v-select
          v-else-if="form.kind === 'related'"
          v-model="form.relationType"
          :items="relationTypeOptions"
          label="Toon"
          item-title="label"
          item-value="value"
        />
        <p v-else class="ar-field__hint">
          Toont alle begrippen uit de Woordenlijst, met een zoekveld en
          downloaden als CSV. De lijst volgt elke wijziging direct.
        </p>

        <p v-if="validationMessage" class="ar-field__hint dialog-error">
          {{ validationMessage }}
        </p>
      </v-card-text>
      <v-card-actions class="justify-end">
        <button
          type="button"
          class="ar-button ar-button--secondary"
          @click="dialogOpen = false"
        >
          Annuleren
        </button>
        <button
          type="button"
          class="ar-button ar-button--primary"
          :disabled="!!validationMessage"
          @click="save"
        >
          {{ editingIndex === null ? 'Invoegen' : 'Toepassen' }}
        </button>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
import {
  AXIS_LABELS,
  COLUMN_LABELS,
  ITEM_LABELS,
  PAGE_TYPE_LABELS,
  describeTableBlock,
  findTableBlocks,
  removeBlock,
  replaceBlock,
  serializeTableBlock,
  type AkListBlockScope,
  type AkTableBlock,
  type AkTableBlockInput,
  type AkTableColumn,
} from '@/utils/ak-blocks'
import ArIcon from '@/components/ui/ArIcon.vue'
import { getRelatedRows, getTableRows } from '@/services/ak-pages'
import type {
  AkPageCmsTreeNode,
  AkTableItemType,
  AkTableRow,
  AkTaxonomyTerm,
} from '@/types/ak'

// Standalone on purpose: it only needs the body text, so the same list and
// dialog can be mounted on another tab without changing how tables are stored.
const props = defineProps<{
  pageId: number
  body: string
  terms: AkTaxonomyTerm[]
  pages: AkPageCmsTreeNode[]
  pageAllowsExport: boolean
}>()

const emit = defineEmits<{
  'update:body': [body: string]
  insert: [markdown: string]
  'show-metadata': []
}>()

const ALL_COLUMNS: AkTableColumn[] = [
  'wetcode',
  'rol',
  'levenscyclus',
  'onderwerp',
]
const SCOPE_AXES = ['ROL', 'LEVENSCYCLUS', 'ONDERWERP']

const kindOptions = [
  {
    value: 'list',
    label: 'Overzicht van vereisten, maatregelen of hulpmiddelen',
  },
  { value: 'related', label: 'Pagina’s waar deze pagina naar verwijst' },
  { value: 'glossary', label: 'Woordenlijst (uit de database)' },
]
const pageTypeOptions = (
  Object.keys(PAGE_TYPE_LABELS) as AkTableItemType[]
).map((value) => ({ value, label: PAGE_TYPE_LABELS[value] }))
const relationTypeOptions = [
  { value: 'VEREISTE', label: 'Vereisten' },
  { value: 'MAATREGEL', label: 'Maatregelen' },
]
const scopeOptions = [
  { value: 'none', label: 'Niet beperken: alles tonen' },
  { value: 'taxonomy', label: 'Een rol, levenscyclusfase of onderwerp' },
  { value: 'relation', label: 'Wat gekoppeld is aan één pagina' },
]
const scopeAxisOptions = SCOPE_AXES.map((value) => ({
  value,
  label: AXIS_LABELS[value],
}))

const blocks = computed(() => findTableBlocks(props.body))

type ShownBlock = Extract<AkTableBlock, { kind: 'list' | 'related' }>

const openKeys = ref(new Set<string>())
const rowsByKey = reactive<Record<string, AkTableRow[] | 'loading' | 'error'>>(
  {}
)

const rowsKey = (block: ShownBlock) =>
  JSON.stringify([block.kind, block.config])

function loadedRows(block: ShownBlock): AkTableRow[] | null {
  const rows = rowsByKey[rowsKey(block)]
  return Array.isArray(rows) ? rows : null
}

async function toggleRows(block: ShownBlock) {
  const key = rowsKey(block)
  const open = new Set(openKeys.value)
  if (open.delete(key)) {
    openKeys.value = open
    return
  }
  open.add(key)
  openKeys.value = open
  if (loadedRows(block)) return
  rowsByKey[key] = 'loading'
  try {
    rowsByKey[key] = (await fetchRows(block)).data
  } catch {
    rowsByKey[key] = 'error'
  }
}

function fetchRows(block: ShownBlock) {
  if (block.kind === 'related') {
    return getRelatedRows(props.pageId, block.config.relationType)
  }
  const { pageType, scope } = block.config
  return getTableRows({
    page_type: pageType,
    ...(scope?.kind === 'taxonomy' && {
      taxonomy_type: scope.taxonomyType,
      taxonomy_value: scope.value,
    }),
    ...(scope?.kind === 'relation' && {
      relation_target_path: scope.targetPath,
    }),
  })
}

const rowMeta = (row: AkTableRow) =>
  [row.wetgeving, ...row.rol, ...row.levenscyclus].filter(Boolean).join(' · ')

// Where a new row of this type goes: the page most existing ones sit under,
// e.g. "Vereisten voor de overheid" for vereisten.
function newItemParentId(pageType: AkTableItemType): number | null {
  const counts = new Map<number, number>()
  for (const page of props.pages) {
    if (page.page_type === pageType && page.parent_id !== null) {
      counts.set(page.parent_id, (counts.get(page.parent_id) ?? 0) + 1)
    }
  }
  let best: number | null = null
  for (const [parentId, count] of counts) {
    if (best === null || count > (counts.get(best) ?? 0)) best = parentId
  }
  return best
}

const termLabel = (taxonomyType: string, slug: string) =>
  props.terms.find((t) => t.taxonomy_type === taxonomyType && t.slug === slug)
    ?.label ?? slug

const dialogOpen = ref(false)
const editingIndex = ref<number | null>(null)
const form = reactive({
  kind: 'list' as 'list' | 'related' | 'glossary',
  pageType: 'VEREISTE' as AkTableItemType,
  scopeKind: 'none' as 'none' | 'taxonomy' | 'relation',
  scopeAxis: 'ROL',
  scopeValue: '',
  scopeTargetPath: '',
  visibleColumns: [...ALL_COLUMNS],
  filters: true,
  exportCsv: false,
  relationType: 'VEREISTE' as 'VEREISTE' | 'MAATREGEL',
})

const availableColumns = computed(() =>
  form.pageType === 'VEREISTE'
    ? ALL_COLUMNS
    : ALL_COLUMNS.filter((column) => column !== 'wetcode')
)

const scopeTermOptions = computed(() =>
  props.terms.filter((term) => term.taxonomy_type === form.scopeAxis)
)

const relationTargetOptions = computed(() =>
  props.pages
    .filter((p) => p.page_type === 'VEREISTE' || p.page_type === 'MAATREGEL')
    .map((p) => ({ path: p.path, label: `${p.title || p.slug} (${p.path})` }))
    .sort((a, b) => a.label.localeCompare(b.label, 'nl'))
)

const validationMessage = computed(() => {
  if (form.kind !== 'list') return ''
  if (form.scopeKind === 'taxonomy' && !form.scopeValue) {
    return 'Kies een waarde om op te beperken.'
  }
  if (form.scopeKind === 'relation' && !form.scopeTargetPath) {
    return 'Kies de pagina om op te beperken.'
  }
  return ''
})

function resetForm() {
  Object.assign(form, {
    kind: 'list',
    pageType: 'VEREISTE',
    scopeKind: 'none',
    scopeAxis: 'ROL',
    scopeValue: '',
    scopeTargetPath: '',
    visibleColumns: [...ALL_COLUMNS],
    filters: true,
    exportCsv: props.pageAllowsExport,
    relationType: 'VEREISTE',
  })
}

function openNew() {
  resetForm()
  editingIndex.value = null
  dialogOpen.value = true
}

function openEdit(index: number) {
  const block = blocks.value[index]
  if (!block) return
  resetForm()
  editingIndex.value = index
  if (block.kind === 'glossary') {
    form.kind = 'glossary'
  } else if (block.kind === 'related') {
    form.kind = 'related'
    form.relationType = block.config.relationType
  } else if (block.kind === 'list') {
    const { config } = block
    form.pageType = config.pageType
    form.visibleColumns = ALL_COLUMNS.filter(
      (column) => !config.hiddenColumns.includes(column)
    )
    form.filters = config.filters ?? true
    form.exportCsv = config.export ?? props.pageAllowsExport
    if (config.scope?.kind === 'taxonomy') {
      form.scopeKind = 'taxonomy'
      form.scopeAxis = config.scope.taxonomyType
      form.scopeValue = config.scope.value
    } else if (config.scope?.kind === 'relation') {
      form.scopeKind = 'relation'
      form.scopeTargetPath = config.scope.targetPath
    }
  } else {
    form.kind = block.blockClass
  }
  dialogOpen.value = true
}

function buildScope(): AkListBlockScope | undefined {
  if (form.scopeKind === 'taxonomy') {
    return {
      kind: 'taxonomy',
      taxonomyType: form.scopeAxis,
      value: form.scopeValue,
    }
  }
  if (form.scopeKind === 'relation') {
    return { kind: 'relation', targetPath: form.scopeTargetPath }
  }
  return undefined
}

function buildBlock(): AkTableBlockInput {
  if (form.kind === 'glossary') return { kind: 'glossary' }
  if (form.kind === 'related') {
    return { kind: 'related', config: { relationType: form.relationType } }
  }
  const scope = buildScope()
  return {
    kind: 'list',
    config: {
      pageType: form.pageType,
      hiddenColumns: availableColumns.value.filter(
        (column) => !form.visibleColumns.includes(column)
      ),
      ...(scope && { scope }),
      filters: form.filters,
      export: form.exportCsv,
    },
  }
}

function save() {
  const markup = serializeTableBlock(buildBlock())
  const block =
    editingIndex.value === null ? undefined : blocks.value[editingIndex.value]
  if (block) {
    emit('update:body', replaceBlock(props.body, block, markup))
  } else {
    emit('insert', markup)
  }
  dialogOpen.value = false
}

function remove(index: number) {
  const block = blocks.value[index]
  if (block) emit('update:body', removeBlock(props.body, block))
}

defineExpose({ openNew })
</script>

<style scoped>
.table-blocks {
  margin-top: var(--ar-space-4);
}

.table-blocks__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--ar-space-3);
}

.table-blocks__list {
  display: grid;
  gap: var(--ar-space-2);
  margin: var(--ar-space-3) 0 0;
  padding: 0;
  list-style: none;
}

.table-blocks__list li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--ar-space-2);
}

.table-blocks__list > li {
  display: grid;
  gap: var(--ar-space-2);
  padding-bottom: var(--ar-space-3);
  border-bottom: 1px solid var(--ar-border-subtle);
}

.table-blocks__list > li:last-child {
  padding-bottom: 0;
  border-bottom: 0;
}

.table-blocks__block,
.table-blocks__rows-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--ar-space-2);
}

.table-blocks__toggle,
.table-blocks__link {
  display: inline-flex;
  align-items: center;
  gap: var(--ar-space-1);
  padding: 0;
  border: 0;
  background: none;
  color: var(--ar-text-link);
  font: inherit;
  text-decoration: underline;
  cursor: pointer;
}

.table-blocks__toggle svg {
  width: 0.875rem;
  height: 0.875rem;
  flex: none;
  transition: transform var(--ar-duration-base) var(--ar-ease);
}

.table-blocks__chevron--open {
  transform: rotate(90deg);
}

.table-blocks__rows-body {
  display: grid;
  gap: var(--ar-space-2);
}

.table-blocks__items {
  display: grid;
  max-height: 24rem;
  overflow-y: auto;
  margin: 0;
  padding: 0;
  list-style: none;
}

.table-blocks__items li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--ar-space-3);
  padding: var(--ar-space-2) 0;
  border-top: 1px solid var(--ar-border-subtle);
}

.table-blocks__item-text {
  display: grid;
}

.table-blocks__item-meta {
  font-size: var(--ar-size-13);
  color: var(--ar-text-muted);
}

.table-blocks__actions {
  display: flex;
  gap: var(--ar-space-1);
}

.table-blocks__invalid,
.dialog-error {
  color: var(--ar-action-danger-text);
}

.dialog-fieldset {
  display: grid;
  gap: var(--ar-space-2);
  margin: 0 0 var(--ar-space-4);
  padding: 0;
  border: 0;
}
</style>
