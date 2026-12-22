<template>
  <ArBreadcrumb :items="[{ label: 'Algoritmekader-pagina\'s' }]" />

  <div class="ar-pageheader">
    <div>
      <h1 tabindex="-1">Pagina's</h1>
      <div class="ar-pageheader__meta">
        <span class="ar-path">/algoritmekader</span>
      </div>
    </div>
    <div class="ar-pageheader__actions">
      <button
        type="button"
        class="ar-button ar-button--primary"
        @click="openCreate(null)"
      >
        <ArIcon name="plus" />
        Nieuwe pagina
      </button>
    </div>
  </div>

  <p v-if="loading">Bezig met laden…</p>

  <template v-else>
    <ArStats :stats="stats" />

    <div class="ar-search tree-search">
      <ArIcon name="search" />
      <label class="ar-visually-hidden" for="tree-search">
        Zoek op titel of pad
      </label>
      <input
        id="tree-search"
        v-model="search"
        class="ar-input"
        type="search"
        placeholder="Zoek op titel of pad"
      />
    </div>

    <p class="ar-field__hint tree-hint">
      <template v-if="isSearching">
        Tijdens het zoeken staat slepen uit; de knoppen achter elke regel werken
        wel.
      </template>
      <template v-else>
        Sleep een pagina om te verplaatsen of te herordenen. Werkt slepen niet,
        of gebruikt u het toetsenbord? De knoppen achter elke regel doen precies
        hetzelfde.
      </template>
    </p>

    <p v-if="isSearching && primeNodes.length === 0" class="ar-empty">
      Geen pagina's gevonden voor "{{ search }}".
    </p>

    <!-- PrimeVue Tree provides the drag-and-drop and the indentation; every
         action it offers is also available through the buttons in the row,
         because dragging alone is not keyboard-operable (WCAG 2.1.1 / 2.5.7).
         The row itself is the design's .ar-tree__row. -->
    <div v-else class="ar-tree">
      <Tree
        v-model:selection-keys="selection"
        v-model:expanded-keys="expandedKeys"
        :value="primeNodes"
        selection-mode="single"
        :meta-key-selection="false"
        :draggable-nodes="!isSearching"
        :droppable-nodes="!isSearching"
        draggable-scope="ak"
        droppable-scope="ak"
        @node-drop="onNodeDrop"
      >
        <!-- The design's chevron instead of PrimeVue's; it turns a quarter
             when the branch is open, like .ar-tree__toggle in the design. -->
        <template #nodetoggleicon="{ expanded }">
          <ArIcon
            name="chevron-right"
            class="tree-chevron"
            :class="{ 'is-open': expanded }"
          />
        </template>
        <template #default="{ node }">
          <div class="ar-tree__row">
            <span v-if="!isSearching" class="ar-tree__grip" aria-hidden="true">
              <ArIcon name="grip" />
            </span>
            <router-link
              :to="{ name: 'ak-page-edit', params: { pageId: node.data.id } }"
              class="ar-tree__title"
            >
              {{ node.label }}
            </router-link>
            <ArPageType :type="node.data.page_type" />
            <ArStatus v-bind="statusOf(node.data)" />
            <span v-if="childCount(node.data) > 0" class="ar-tree__children">
              {{ childLabel(node.data) }}
            </span>
            <span class="ar-tree__modified">
              {{ formatShortDate(node.data.last_edited_dt) }}
            </span>
            <span class="ar-tree__actions">
              <button
                type="button"
                class="ar-iconbutton"
                :aria-label="`Omhoog: ${node.label}`"
                :disabled="busy"
                @click.stop="nudge(node.data, -1)"
              >
                <ArIcon name="arrow-up" />
              </button>
              <button
                type="button"
                class="ar-iconbutton"
                :aria-label="`Omlaag: ${node.label}`"
                :disabled="busy"
                @click.stop="nudge(node.data, 1)"
              >
                <ArIcon name="arrow-down" />
              </button>
              <button
                type="button"
                class="ar-iconbutton"
                :aria-label="`Nieuwe pagina onder: ${node.label}`"
                @click.stop="openCreate(node.data.id)"
              >
                <ArIcon name="plus" />
              </button>
              <ArRowMenu
                :label="`Meer acties voor ${node.label}`"
                :disabled="busy"
                :items="rowActions(node.data)"
              />
            </span>
          </div>
        </template>
      </Tree>
    </div>
  </template>

  <!-- Nieuwe pagina -->
  <v-dialog v-model="showCreate" width="520">
    <v-card>
      <v-card-title>Nieuwe pagina</v-card-title>
      <v-card-text>
        <p class="dialog-hint">
          De pagina wordt als concept aangemaakt en is pas zichtbaar voor
          bezoekers nadat u hem publiceert.
        </p>
        <v-select
          v-model="createParentId"
          :items="parentOptions"
          item-title="label"
          item-value="id"
          label="Bovenliggende pagina"
        />
        <div class="ar-notice dialog-notice" aria-live="polite">
          <ArIcon name="info" />
          <p>
            <strong
              >Wordt een {{ kindLabel(createType).toLowerCase() }}.</strong
            >
            {{ createTypeHint }}
          </p>
        </div>
        <v-text-field v-model="createTitle" label="Titel" autofocus />
        <v-text-field
          v-model="createSlug"
          label="URL-deel (slug)"
          :hint="slugHint"
          persistent-hint
        />
        <div v-if="createDepthWarning" class="ar-notice dialog-notice">
          <ArIcon name="info" />
          <p>{{ createDepthWarning }}</p>
        </div>
      </v-card-text>
      <v-card-actions class="justify-end">
        <button
          type="button"
          class="ar-button ar-button--secondary"
          @click="showCreate = false"
        >
          Annuleren
        </button>
        <button
          type="button"
          class="ar-button ar-button--primary"
          :disabled="busy || !createTitle.trim()"
          @click="onCreate"
        >
          Aanmaken
        </button>
      </v-card-actions>
    </v-card>
  </v-dialog>

  <!-- Verplaatsen -->
  <v-dialog v-model="showMove" width="520">
    <v-card>
      <v-card-title>Verplaatsen</v-card-title>
      <v-card-text>
        <p class="dialog-hint">
          <strong>{{ moveTarget?.title || moveTarget?.slug }}</strong> verhuist
          met al haar onderliggende pagina's mee. Alle oude URL's blijven werken
          via een automatische doorverwijzing.
        </p>
        <v-select
          v-model="moveParentId"
          :items="moveOptions"
          item-title="label"
          item-value="id"
          label="Nieuwe bovenliggende pagina"
        />
        <template v-if="moveTypeMismatch && moveTarget">
          <p class="dialog-hint move-type">
            Dit blijft een
            {{ kindLabel(moveTarget.page_type).toLowerCase() }}: verplaatsen
            verandert de soort niet.
          </p>
          <label class="ar-check">
            <input v-model="moveChangeType" type="checkbox" />
            Ook de soort wijzigen naar
            {{ kindLabel(moveParentChildType).toLowerCase() }}
          </label>
          <p
            v-if="!moveChangeType && isTableItemType(moveParentChildType)"
            class="ar-field__hint"
          >
            Zonder deze wijziging wordt een nieuwe pagina onder dit overzicht
            daarna een gewone pagina in plaats van een
            {{ kindLabel(moveParentChildType).toLowerCase() }}.
          </p>
          <AkTypeChangePreview
            v-if="moveChangeType"
            :page-id="moveTarget.id"
            :to-type="moveParentChildType"
            leaving-parent
          />
        </template>
      </v-card-text>
      <v-card-actions class="justify-end">
        <button
          type="button"
          class="ar-button ar-button--secondary"
          @click="showMove = false"
        >
          Annuleren
        </button>
        <button
          type="button"
          class="ar-button ar-button--primary"
          :disabled="busy"
          @click="onMove"
        >
          Verplaatsen
        </button>
      </v-card-actions>
    </v-card>
  </v-dialog>

  <!-- Verwijderen -->
  <algreg-warning-dialog
    v-model="showDelete"
    title="Verwijderen kan niet ongedaan worden gemaakt."
    @confirmed="onDelete"
  >
    <span v-if="deletePreview">
      <strong>{{ deletePreview.title || deletePreview.path }}</strong> wordt
      verwijderd<template v-if="deletePreview.descendant_count > 0">
        , samen met {{ deletePreview.descendant_count }} onderliggende
        pagina('s)</template
      >. Ook de revisiehistorie verdwijnt.
    </span>
  </algreg-warning-dialog>
</template>

<script setup lang="ts">
import Tree from 'primevue/tree'
import AlgregWarningDialog from '@/components/AlgregWarningDialog.vue'
import AkTypeChangePreview from '@/components/AkTypeChangePreview.vue'
import ArBreadcrumb from '@/components/ui/ArBreadcrumb.vue'
import ArIcon from '@/components/ui/ArIcon.vue'
import ArPageType from '@/components/ui/ArPageType.vue'
import ArRowMenu, { type RowMenuItem } from '@/components/ui/ArRowMenu.vue'
import ArStats from '@/components/ui/ArStats.vue'
import ArStatus from '@/components/ui/ArStatus.vue'
import {
  changePageType,
  createPage,
  deletePage,
  getDeletePreview,
  getPages,
  movePage,
  reorderPages,
} from '@/services/ak-pages'
import { buildAkTree, filterAkTree } from '@/composables/useAkTree'
import { useSnackbarStore, SnackbarTheme } from '@/store/snackbar'
import { pagesSummary, useWorkspaceStore } from '@/store/workspace'
import { formatShortDate } from '@/utils/formatDate'
import { publicationStatus } from '@/utils/publicationStatus'
import {
  PAGE_KINDS,
  PAGE_TYPE_LABELS,
  isTableItemType,
  kindLabel,
} from '@/utils/ak-blocks'
import type {
  AkChangeablePageType,
  AkPageCmsTreeNode,
  AkPageDeletePreview,
  AkTreeNode,
  PrimeTreeNode,
} from '@/types/ak'

const snackbar = useSnackbarStore()
const router = useRouter()
const route = useRoute()

const workspaceStore = useWorkspaceStore()

const nodes = ref<AkPageCmsTreeNode[]>([])
const loading = ref(true)
const busy = ref(false)
const selection = ref<Record<string, boolean>>({})
const expandedKeys = ref<Record<string, boolean>>({})
const search = ref('')

const showCreate = ref(false)
const createParentId = ref<number | null>(null)
const createTitle = ref('')
const createSlug = ref('')

const showMove = ref(false)
const moveTarget = ref<AkTreeNode | null>(null)
const moveParentId = ref<number | null>(null)
const moveChangeType = ref(false)

const showDelete = ref(false)
const deletePreview = ref<AkPageDeletePreview | null>(null)

const tree = computed(() => buildAkTree(nodes.value))
const isSearching = computed(() => search.value.trim() !== '')
const filtered = computed(() => filterAkTree(tree.value, search.value))

const childCounts = computed(() => {
  const counts = new Map<number, number>()
  for (const node of nodes.value) {
    if (node.parent_id !== null) {
      counts.set(node.parent_id, (counts.get(node.parent_id) ?? 0) + 1)
    }
  }
  return counts
})
const childCount = (node: AkTreeNode) => childCounts.value.get(node.id) ?? 0
const childLabel = (node: AkTreeNode) => {
  const count = childCount(node)
  return count === 1 ? '1 subpagina' : `${count} subpagina's`
}

const statusOf = (node: AkPageCmsTreeNode) =>
  publicationStatus(node.is_published, node.has_unpublished_changes)

const stats = computed(() => {
  const waiting = nodes.value.filter(
    (n) => !n.is_published || n.has_unpublished_changes
  ).length
  const lastPublished = nodes.value
    .map((n) => n.published_dt)
    .filter((value): value is string => value !== null)
    .sort()
    .at(-1)
  return [
    { value: nodes.value.length, label: "Pagina's" },
    { value: waiting, label: 'Concept, nog niet live' },
    { value: formatShortDate(lastPublished), label: 'Laatst gepubliceerd' },
  ]
})

function rowActions(node: AkTreeNode): RowMenuItem[] {
  return [
    { label: 'Verplaatsen naar…', action: () => openMove(node) },
    { label: 'Verwijderen', danger: true, action: () => openDelete(node) },
  ]
}

// Searching opens every branch with a match; clearing the search puts back
// whatever the editor had open before.
let expandedBeforeSearch: Record<string, boolean> = {}
watch(isSearching, (searching) => {
  if (searching) {
    expandedBeforeSearch = expandedKeys.value
  } else {
    expandedKeys.value = expandedBeforeSearch
  }
})
watch(
  () => filtered.value.expandIds,
  (ids) => {
    if (!isSearching.value) return
    expandedKeys.value = Object.fromEntries(
      [...ids].map((id) => [String(id), true])
    )
  }
)

function toPrime(list: AkTreeNode[]): PrimeTreeNode[] {
  return list.map((node) => ({
    key: String(node.id),
    label: node.title || node.slug,
    data: node,
    children: node.children.length ? toPrime(node.children) : undefined,
  }))
}
const primeNodes = computed(() => toPrime(filtered.value.roots))

// Flat "— — Titel" list for the parent pickers, so depth is visible in a
// plain <select> without needing a second tree widget.
const parentOptions = computed(() => [
  { id: null as number | null, label: '(bovenaan, geen bovenliggende pagina)' },
  ...nodes.value
    .slice()
    .sort((a, b) => a.path.localeCompare(b.path))
    .map((n) => ({
      id: n.id as number | null,
      label: `${'— '.repeat(Math.max(0, n.depth - 1))}${n.title || n.slug}`,
    })),
])

// A page may not move under itself or its own descendants -- the backend
// refuses it, but offering the choice at all would just invite the error.
const moveOptions = computed(() => {
  const target = moveTarget.value
  if (!target) return parentOptions.value
  const blocked = new Set<number>()
  const collect = (node: AkTreeNode) => {
    blocked.add(node.id)
    node.children.forEach(collect)
  }
  collect(target)
  return parentOptions.value.filter((o) => o.id === null || !blocked.has(o.id))
})

const childTypeOf = (parentId: number | null): AkChangeablePageType => {
  const type = nodes.value.find((n) => n.id === parentId)?.child_type
  return type && type in PAGE_KINDS ? (type as AkChangeablePageType) : 'PAGE'
}

const createType = computed(() => childTypeOf(createParentId.value))
const createTypeHint = computed(() => {
  const type = createType.value
  if (isTableItemType(type)) {
    return `Verschijnt in de ${PAGE_TYPE_LABELS[type].toLowerCase()}tabellen en krijgt Code en Classificatie.`
  }
  const overviews = nodes.value
    .filter((n) => n.page_type === 'SECTION' && isTableItemType(n.child_type))
    .map((n) => `'${n.title || n.slug}'`)
  const example = overviews.length ? ` (${overviews.join(', ')})` : ''
  return (
    'Staat in geen enkele tabel. Voor een vereiste, maatregel of hulpmiddel ' +
    `kiest u het overzicht van die soort als bovenliggende pagina${example}. ` +
    'De soort is later te wijzigen onder Metadata.'
  )
})

const moveParentChildType = computed(() => childTypeOf(moveParentId.value))
const moveTypeMismatch = computed(
  () =>
    !!moveTarget.value &&
    moveTarget.value.page_type in PAGE_KINDS &&
    moveParentId.value !== moveTarget.value.parent_id &&
    moveParentChildType.value !== moveTarget.value.page_type
)
watch(moveParentId, () => {
  moveChangeType.value = false
})

const slugHint = computed(() =>
  createSlug.value
    ? 'Dit deel komt in de URL te staan.'
    : 'Leeg laten: wordt afgeleid uit de titel.'
)

const createDepthWarning = computed(() => {
  if (createParentId.value === null) return null
  const parent = nodes.value.find((n) => n.id === createParentId.value)
  if (parent && parent.depth >= 3) {
    return (
      'Deze pagina komt dieper te staan dan de zijbalk toont (twee niveaus). ' +
      'De pagina bestaat en is via een link bereikbaar, maar verschijnt niet ' +
      'in de navigatie.'
    )
  }
  return null
})

function errorMessage(error: unknown, fallback: string): string {
  return typeof error === 'object' && error !== null && 'data' in error
    ? String(error.data)
    : fallback
}

async function load() {
  const response = await getPages()
  nodes.value = response.data
  workspaceStore.report('kader', pagesSummary(nodes.value.length))
}

async function reload() {
  try {
    await load()
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'De paginaboom kon niet worden geladen.'),
      theme: SnackbarTheme.error,
    })
  }
}

function siblingsOf(node: AkTreeNode): AkPageCmsTreeNode[] {
  return nodes.value
    .filter((n) => n.parent_id === node.parent_id)
    .sort((a, b) => a.position - b.position || a.id - b.id)
}

/** Keyboard/pointer equivalent of dragging a page up or down one place. */
async function nudge(node: AkTreeNode, direction: -1 | 1) {
  const siblings = siblingsOf(node)
  const index = siblings.findIndex((s) => s.id === node.id)
  const target = index + direction
  if (index < 0 || target < 0 || target >= siblings.length) return

  const ordered = siblings.map((s) => s.id)
  ordered.splice(target, 0, ordered.splice(index, 1)[0])

  busy.value = true
  try {
    const response = await reorderPages(node.parent_id, ordered)
    nodes.value = response.data
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Herordenen is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    busy.value = false
  }
}

/**
 * Translate a drop into the same move call the dialog makes -- the backend
 * re-derives paths and writes the redirects either way.
 *
 * `dropPosition` is relative to the drop *node*, not an absolute index:
 *   0  = become a child of it
 *  -1  = become its previous sibling
 *   1  = become its next sibling
 * so "which parent" depends on that value, not just on `dropNode`.
 */
async function onNodeDrop(event: {
  dragNode: PrimeTreeNode
  dropNode?: PrimeTreeNode
  dropPosition: -1 | 0 | 1
  index: number
}) {
  const dragged = event.dragNode?.data
  if (!dragged) return

  const target = event.dropNode?.data ?? null
  const droppedInto = event.dropPosition === 0
  // Dropping *into* a node makes it the parent; dropping beside one makes them siblings.
  let newParentId = null
  if (target) newParentId = droppedInto ? target.id : target.parent_id
  // Dropping *into* a node appends; dropping beside one takes that slot.
  const position = droppedInto ? null : event.index

  busy.value = true
  try {
    const response = await movePage(dragged.id, {
      parent_id: newParentId,
      position,
    })
    await load()
    const moved = response.data.redirects_written
    snackbar.add({
      message:
        moved > 0
          ? `Verplaatst. ${moved} oude URL('s) blijven werken via een doorverwijzing.`
          : 'Verplaatst.',
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    // Most likely a cycle or a slug collision; the tree is reloaded so the UI
    // never keeps showing a move the server rejected.
    snackbar.add({
      message: errorMessage(error, 'Verplaatsen is mislukt.'),
      theme: SnackbarTheme.error,
    })
    await reload()
  } finally {
    busy.value = false
  }
}

function openCreate(parentId: number | null) {
  createParentId.value = parentId
  createTitle.value = ''
  createSlug.value = ''
  showCreate.value = true
}

async function onCreate() {
  busy.value = true
  try {
    const response = await createPage({
      parent_id: createParentId.value,
      title: createTitle.value.trim(),
      slug: createSlug.value.trim() || null,
    })
    showCreate.value = false
    snackbar.add({
      message: `'${response.data.slug}' aangemaakt als concept. Nog niet zichtbaar voor bezoekers.`,
      theme: SnackbarTheme.success,
    })
    if (isTableItemType(response.data.page_type)) {
      await router.push({
        name: 'ak-page-edit',
        params: { pageId: response.data.id },
        query: { tab: 'metadata' },
      })
      return
    }
    await load()
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Aanmaken is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    busy.value = false
  }
}

function openMove(node: AkTreeNode) {
  moveTarget.value = node
  moveParentId.value = node.parent_id
  moveChangeType.value = false
  showMove.value = true
}

async function onMove() {
  if (!moveTarget.value) return
  const pageId = moveTarget.value.id
  const newType =
    moveTypeMismatch.value && moveChangeType.value
      ? moveParentChildType.value
      : null
  busy.value = true
  try {
    const response = await movePage(pageId, { parent_id: moveParentId.value })
    showMove.value = false
    let soort = ''
    let theme = SnackbarTheme.success
    if (newType) {
      try {
        await changePageType(pageId, newType)
        soort = ` Soort gewijzigd naar ${kindLabel(newType).toLowerCase()}.`
      } catch {
        soort =
          ' De soort kon niet worden gewijzigd; probeer het onder Metadata.'
        theme = SnackbarTheme.error
      }
    }
    await load()
    snackbar.add({
      message: `Verplaatst. ${response.data.redirects_written} oude URL('s) blijven werken.${soort}`,
      theme,
    })
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Verplaatsen is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    busy.value = false
  }
}

async function openDelete(node: AkTreeNode) {
  try {
    const response = await getDeletePreview(node.id)
    deletePreview.value = response.data
    showDelete.value = true
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Kon niet bepalen wat er verwijderd wordt.'),
      theme: SnackbarTheme.error,
    })
  }
}

async function onDelete() {
  if (!deletePreview.value) return
  const removed = deletePreview.value.descendant_count + 1
  busy.value = true
  try {
    await deletePage(deletePreview.value.page_id)
    await load()
    snackbar.add({
      message: `${removed} pagina('s) verwijderd.`,
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Verwijderen is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    busy.value = false
    deletePreview.value = null
  }
}

onMounted(async () => {
  await reload()
  loading.value = false
  const parentId = Number(route.query.nieuwOnder)
  if (parentId && nodes.value.some((node) => node.id === parentId)) {
    openCreate(parentId)
    await router.replace({ query: {} })
  }
})
</script>

<style scoped>
.tree-search {
  margin-bottom: var(--ar-space-3);
}

.tree-hint {
  margin-bottom: var(--ar-space-3);
}

.dialog-hint {
  margin-bottom: var(--ar-space-4);
  color: var(--ar-text-muted);
}

.dialog-notice {
  margin: var(--ar-space-3) 0;
}

.move-type {
  margin: var(--ar-space-3) 0 var(--ar-space-2);
}

/* PrimeVue wraps the row in its own node content (which carries the border
   and hover, see _cms.scss); the row just fills the rest of that line so the
   date and actions line up on the right. */
.ar-tree__row {
  flex: 1;
  min-width: 0;
  padding-left: 0;
  border-bottom: 0;
}

.ar-tree__row:hover {
  background: none;
}
</style>
