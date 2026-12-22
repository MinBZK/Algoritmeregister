<template>
  <ArBreadcrumb :items="[{ label: 'Algoritmeregister-pagina\'s' }]" />

  <div class="ar-pageheader">
    <div>
      <h1 tabindex="-1">Teksten</h1>
      <p class="ar-pageheader__lead">
        Nederlandse teksten van het Algoritmeregister (footer, veelgestelde
        vragen, homepage en meer).
      </p>
    </div>
    <div class="ar-pageheader__actions">
      <button
        type="button"
        class="ar-button ar-button--primary"
        @click="openCreateGroup()"
      >
        <ArIcon name="plus" />
        Nieuwe groep
      </button>
    </div>
  </div>

  <p v-if="loading">Bezig met laden…</p>

  <template v-else>
    <ArStats :stats="stats" />

    <div class="ar-notice">
      <ArIcon name="info" />
      <p>
        Iedere tekst is direct gekoppeld aan een tekst-aanroep in de
        website-code. Nieuwe groepen of velden aanmaken is alleen nodig als een
        ontwikkelaar daar zelf al code voor heeft gebouwd.
      </p>
    </div>

    <div class="ar-search list-search">
      <ArIcon name="search" />
      <label class="ar-visually-hidden" for="ar-search">
        Zoek op groep of veld
      </label>
      <input
        id="ar-search"
        v-model="search"
        class="ar-input"
        type="search"
        placeholder="Zoek op groep of veld"
      />
    </div>

    <p v-if="visibleGroups.length === 0" class="ar-empty">
      {{
        search
          ? `Geen teksten gevonden voor "${search}".`
          : 'Er zijn nog geen teksten.'
      }}
    </p>

    <!-- Same look as the Algoritmekader page tree, one level deep: a group
         row that opens to show its fields. -->
    <div v-else class="ar-tree">
      <ul class="ar-tree__group">
        <li v-for="group in visibleGroups" :key="group.key">
          <div class="ar-tree__row">
            <button
              type="button"
              class="ar-tree__toggle"
              :aria-expanded="isOpen(group.key)"
              :aria-controls="groupListId(group.key)"
              :aria-label="`Velden van ${group.key} ${isOpen(group.key) ? 'inklappen' : 'uitklappen'}`"
              @click="toggleGroup(group.key)"
            >
              <ArIcon name="chevron-right" />
            </button>
            <button
              type="button"
              class="group-name ar-tree__title"
              @click="toggleGroup(group.key)"
            >
              {{ group.key }}
            </button>
            <span class="ar-tree__children">
              {{ group.rows.length }}
              {{ group.rows.length === 1 ? 'tekst' : 'teksten' }}
            </span>
            <ArStatus
              v-if="group.waiting > 0"
              variant="draft"
              :label="`${group.waiting} niet live`"
            />
            <span class="ar-tree__actions group-actions">
              <button
                type="button"
                class="ar-iconbutton"
                :aria-label="`Nieuw veld in ${group.key}`"
                @click="openCreateField(group.key, group.id)"
              >
                <ArIcon name="plus" />
              </button>
              <button
                type="button"
                class="ar-iconbutton"
                :aria-label="`Groep ${group.key} verwijderen`"
                @click="openDeleteGroup(group.key, group.id)"
              >
                <ArIcon name="trash" />
              </button>
            </span>
          </div>

          <ul
            v-show="isOpen(group.key)"
            :id="groupListId(group.key)"
            class="ar-tree__group ar-tree__group--nested"
          >
            <li v-for="row in group.rows" :key="row.field_id">
              <div class="ar-tree__row">
                <span
                  class="ar-tree__toggle ar-tree__toggle--placeholder"
                  aria-hidden="true"
                ></span>
                <router-link
                  class="ar-tree__title"
                  :to="{
                    name: 'ar-field-edit',
                    params: { fieldId: row.field_id },
                  }"
                >
                  {{ row.field_key }}
                </router-link>
                <ArStatus
                  v-bind="
                    publicationStatus(
                      row.is_published,
                      row.has_unpublished_changes
                    )
                  "
                />
                <code class="ar-callkey">{{ callKey(row) }}</code>
                <span class="ar-tree__actions">
                  <button
                    type="button"
                    class="ar-iconbutton"
                    :aria-label="`Veld ${row.field_key} verwijderen`"
                    @click="openDeleteField(row)"
                  >
                    <ArIcon name="trash" />
                  </button>
                </span>
              </div>
            </li>
          </ul>
        </li>
      </ul>
    </div>
  </template>

  <!-- Nieuwe groep -->
  <v-dialog v-model="showCreateGroup" width="480">
    <v-card>
      <v-card-title>Nieuwe groep</v-card-title>
      <v-card-text>
        <v-text-field
          v-model="createGroupKey"
          label="Groep-sleutel (group_key)"
          hint="Moet exact overeenkomen met wat een ontwikkelaar in de code gebruikt, bv. 'Footer: Voorbeeld'"
          persistent-hint
          autofocus
        />
        <v-text-field
          v-model="createGroupDescription"
          label="Omschrijving (optioneel)"
          class="mt-3"
        />
      </v-card-text>
      <v-card-actions class="justify-end">
        <button
          type="button"
          class="ar-button ar-button--secondary"
          @click="showCreateGroup = false"
        >
          Annuleren
        </button>
        <button
          type="button"
          class="ar-button ar-button--primary"
          :disabled="busy || !createGroupKey.trim()"
          @click="onCreateGroup"
        >
          Aanmaken
        </button>
      </v-card-actions>
    </v-card>
  </v-dialog>

  <!-- Nieuw veld -->
  <v-dialog v-model="showCreateField" width="560">
    <v-card>
      <v-card-title>Nieuw veld in "{{ createFieldGroupKey }}"</v-card-title>
      <v-card-text>
        <v-text-field
          v-model="createFieldKey"
          label="Veld-sleutel (field_key)"
          hint="Moet exact overeenkomen met wat een ontwikkelaar in de code gebruikt, bv. 'content'"
          persistent-hint
          autofocus
        />
        <label class="ar-check field-html">
          <input v-model="createFieldIsHtml" type="checkbox" />
          Rijke tekst (wordt als HTML getoond op de site)
        </label>
        <v-textarea
          v-model="createFieldBody"
          label="Eerste tekst (optioneel, direct live)"
          rows="4"
        />
      </v-card-text>
      <v-card-actions class="justify-end">
        <button
          type="button"
          class="ar-button ar-button--secondary"
          @click="showCreateField = false"
        >
          Annuleren
        </button>
        <button
          type="button"
          class="ar-button ar-button--primary"
          :disabled="busy || !createFieldKey.trim()"
          @click="onCreateField"
        >
          Aanmaken
        </button>
      </v-card-actions>
    </v-card>
  </v-dialog>

  <!-- Groep verwijderen -->
  <algreg-warning-dialog
    v-model="showDeleteGroup"
    title="Verwijderen kan niet ongedaan worden gemaakt."
    @confirmed="onDeleteGroup"
  >
    <span v-if="deleteGroupKey">
      Groep <strong>{{ deleteGroupKey }}</strong> wordt verwijderd. Dit lukt
      alleen als er geen velden meer aan hangen.
    </span>
  </algreg-warning-dialog>

  <!-- Veld verwijderen -->
  <algreg-warning-dialog
    v-model="showDeleteField"
    title="Verwijderen kan niet ongedaan worden gemaakt."
    @confirmed="onDeleteField"
  >
    <span v-if="deleteFieldTarget">
      Veld <strong>{{ deleteFieldTarget.field_key }}</strong> in
      <strong>{{ deleteFieldTarget.group_key }}</strong> wordt verwijderd, met
      zijn hele revisiegeschiedenis. De bijbehorende tekst-aanroep in de
      website-code valt daarna terug op de kale sleuteltekst totdat een
      ontwikkelaar die aanroep ook verwijdert — er stopt niets met werken, maar
      bezoekers zien tijdelijk rommelige tekst.
    </span>
  </algreg-warning-dialog>
</template>

<script setup lang="ts">
import AlgregWarningDialog from '@/components/AlgregWarningDialog.vue'
import ArBreadcrumb from '@/components/ui/ArBreadcrumb.vue'
import ArIcon from '@/components/ui/ArIcon.vue'
import ArStats from '@/components/ui/ArStats.vue'
import ArStatus from '@/components/ui/ArStatus.vue'
import {
  createField,
  createGroup,
  deleteField,
  deleteGroup,
  getOverview,
} from '@/services/ar-content'
import { useSnackbarStore, SnackbarTheme } from '@/store/snackbar'
import { fieldsSummary, useWorkspaceStore } from '@/store/workspace'
import { publicationStatus } from '@/utils/publicationStatus'
import type { ArContentOverviewRow } from '@/types/ar-content'

const snackbar = useSnackbarStore()
const workspaceStore = useWorkspaceStore()

const rows = ref<ArContentOverviewRow[]>([])
const loading = ref(true)
const busy = ref(false)
const search = ref('')
const openGroups = ref(new Set<string>())

interface ContentGroup {
  key: string
  id: number
  rows: ArContentOverviewRow[]
  waiting: number
}

const isWaiting = (row: ArContentOverviewRow) =>
  !row.is_published || row.has_unpublished_changes

// The overview is one flat row per field; group it here, alphabetically.
const groups = computed<ContentGroup[]>(() => {
  const byKey = new Map<string, ContentGroup>()
  for (const row of rows.value) {
    const group = byKey.get(row.group_key) ?? {
      key: row.group_key,
      id: row.group_id,
      rows: [],
      waiting: 0,
    }
    group.rows.push(row)
    if (isWaiting(row)) group.waiting += 1
    byKey.set(row.group_key, group)
  }
  const sorted = [...byKey.values()].sort((a, b) => a.key.localeCompare(b.key))
  sorted.forEach((group) =>
    group.rows.sort((a, b) => a.field_key.localeCompare(b.field_key))
  )
  return sorted
})

// A group matches as a whole on its own name; otherwise only its matching
// fields are shown.
const visibleGroups = computed<ContentGroup[]>(() => {
  const needle = search.value.trim().toLowerCase()
  if (!needle) return groups.value
  return groups.value.flatMap((group) => {
    if (group.key.toLowerCase().includes(needle)) return [group]
    const matching = group.rows.filter((row) =>
      row.field_key.toLowerCase().includes(needle)
    )
    return matching.length > 0 ? [{ ...group, rows: matching }] : []
  })
})

const stats = computed(() => [
  { value: rows.value.length, label: 'Teksten' },
  { value: groups.value.length, label: 'Groepen' },
  {
    value: rows.value.filter(isWaiting).length,
    label: 'Concept, nog niet live',
  },
])

// While searching every remaining group is open, so matches are visible.
const isOpen = (key: string) =>
  search.value.trim() !== '' || openGroups.value.has(key)

function toggleGroup(key: string) {
  const next = new Set(openGroups.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  openGroups.value = next
}

const groupListId = (key: string) =>
  `ar-group-${key.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`

function callKey(row: ArContentOverviewRow): string {
  return `p('${row.group_key}.${row.field_key}')`
}

const showCreateGroup = ref(false)
const createGroupKey = ref('')
const createGroupDescription = ref('')

const showCreateField = ref(false)
const createFieldGroupKey = ref('')
const createFieldKey = ref('')
const createFieldIsHtml = ref(false)
const createFieldBody = ref('')
// Set right before the dialog opens, either from an existing group or
// straight from createGroup()'s response (brand-new, still-empty group --
// see onCreateGroup).
let createFieldGroupId: number | null = null

const showDeleteGroup = ref(false)
const deleteGroupId = ref<number | null>(null)
const deleteGroupKey = ref('')

const showDeleteField = ref(false)
const deleteFieldTarget = ref<ArContentOverviewRow | null>(null)

function errorMessage(error: unknown, fallback: string): string {
  return typeof error === 'object' && error !== null && 'data' in error
    ? String(error.data)
    : fallback
}

async function load() {
  const response = await getOverview()
  rows.value = response.data
  workspaceStore.report('register', fieldsSummary(rows.value.length))
}

async function reload() {
  try {
    await load()
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Het overzicht kon niet worden geladen.'),
      theme: SnackbarTheme.error,
    })
  }
}

function openCreateGroup() {
  createGroupKey.value = ''
  createGroupDescription.value = ''
  showCreateGroup.value = true
}

async function onCreateGroup() {
  busy.value = true
  try {
    const response = await createGroup({
      group_key: createGroupKey.value.trim(),
      description: createGroupDescription.value.trim() || null,
    })
    showCreateGroup.value = false
    await load()
    snackbar.add({
      message: `Groep '${createGroupKey.value}' aangemaakt.`,
      theme: SnackbarTheme.success,
    })
    // A brand-new group has zero fields, so it has no row in the (flat,
    // field-driven) overview yet -- there would be nothing to click "Nieuw
    // veld" on. Chain straight into that dialog instead, using the group_id
    // this response already gives us.
    openCreateField(response.data.group_key, response.data.id)
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Aanmaken van de groep is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    busy.value = false
  }
}

function openCreateField(groupKey: string, groupId: number) {
  createFieldGroupId = groupId
  createFieldGroupKey.value = groupKey
  createFieldKey.value = ''
  createFieldIsHtml.value = false
  createFieldBody.value = ''
  showCreateField.value = true
}

async function onCreateField() {
  if (createFieldGroupId === null) return
  busy.value = true
  try {
    await createField(createFieldGroupId, {
      field_key: createFieldKey.value.trim(),
      is_html: createFieldIsHtml.value,
      body: createFieldBody.value,
    })
    showCreateField.value = false
    await load()
    openGroups.value = new Set([...openGroups.value, createFieldGroupKey.value])
    snackbar.add({
      message: `Veld '${createFieldKey.value}' aangemaakt en gepubliceerd.`,
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Aanmaken van het veld is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    busy.value = false
  }
}

function openDeleteGroup(groupKey: string, groupId: number) {
  deleteGroupKey.value = groupKey
  deleteGroupId.value = groupId
  showDeleteGroup.value = true
}

async function onDeleteGroup() {
  if (deleteGroupId.value === null) return
  busy.value = true
  try {
    await deleteGroup(deleteGroupId.value)
    await load()
    snackbar.add({
      message: `Groep '${deleteGroupKey.value}' verwijderd.`,
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Verwijderen van de groep is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    busy.value = false
  }
}

function openDeleteField(row: ArContentOverviewRow) {
  deleteFieldTarget.value = row
  showDeleteField.value = true
}

async function onDeleteField() {
  if (!deleteFieldTarget.value) return
  busy.value = true
  try {
    await deleteField(deleteFieldTarget.value.field_id)
    await load()
    snackbar.add({
      message: `Veld '${deleteFieldTarget.value.field_key}' verwijderd.`,
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Verwijderen van het veld is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    busy.value = false
    deleteFieldTarget.value = null
  }
}

onMounted(async () => {
  await reload()
  loading.value = false
})
</script>

<style scoped>
.list-search {
  margin-bottom: var(--ar-space-3);
}

.group-name {
  border: 0;
  background: none;
  padding: 0;
  text-align: left;
}

.group-name:hover {
  text-decoration: underline;
  text-underline-offset: 2px;
}

/* In the date column's place (the design's .ar-tree__modified). */
.ar-callkey {
  margin-left: auto;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}

/* The group row has no date column, so its actions take the right edge. */
.group-actions {
  margin-left: auto;
}

.field-html {
  margin: var(--ar-space-3) 0;
}
</style>
