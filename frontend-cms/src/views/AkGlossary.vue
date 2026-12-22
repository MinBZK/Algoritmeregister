<template>
  <ArBreadcrumb
    :items="[
      { label: 'Algoritmekader-pagina\'s', to: { name: 'ak-pages' } },
      { label: 'Woordenlijst' },
    ]"
  />

  <div class="ar-pageheader">
    <div>
      <h1 tabindex="-1">Woordenlijst</h1>
      <p class="ar-pageheader__lead">
        De begrippen van de woordenlijst op de site: de pagina met het
        woordenlijstblok, nu "Woordenlijst" onder Soorten algoritmes en AI. Een
        wijziging staat daar direct, zonder te publiceren. De uitleg die in de
        tekst van alle pagina's verschijnt als u met de muis over een begrip
        gaat, wordt op de achtergrond bijgewerkt; dat duurt van enkele seconden
        tot ongeveer een minuut. Alleen exact dezelfde schrijfwijze wordt
        gemarkeerd (hoofdletters en meervoud tellen mee); voeg een andere vorm
        toe als eigen begrip.
      </p>
    </div>
    <div class="ar-pageheader__actions">
      <button
        type="button"
        class="ar-button ar-button--primary"
        @click="openEdit(null)"
      >
        <ArIcon name="plus" />
        Nieuw begrip
      </button>
    </div>
  </div>

  <p v-if="loading">Bezig met laden…</p>

  <template v-else>
    <div class="ar-search glossary-search">
      <ArIcon name="search" />
      <label class="ar-visually-hidden" for="glossary-search">
        Zoek op begrip of uitleg
      </label>
      <input
        id="glossary-search"
        v-model="search"
        class="ar-input"
        type="search"
        placeholder="Zoek op begrip of uitleg"
      />
    </div>

    <v-data-table
      :headers="headers"
      :items="filtered"
      :items-per-page="25"
      :items-per-page-options="[25, 50, 100]"
      no-data-text="Geen begrippen gevonden."
    >
      <template #[`item.actions`]="{ item }">
        <span class="glossary-actions">
          <button
            type="button"
            class="ar-button ar-button--secondary ar-button--sm"
            @click="openEdit(item)"
          >
            Bewerken
            <span class="ar-visually-hidden">{{ item.term }}</span>
          </button>
          <button
            type="button"
            class="ar-button ar-button--ghost ar-button--sm"
            @click="askDelete(item)"
          >
            Verwijderen
            <span class="ar-visually-hidden">{{ item.term }}</span>
          </button>
        </span>
      </template>
    </v-data-table>
  </template>

  <v-dialog v-model="showEdit" width="560">
    <v-card>
      <v-card-title>
        {{ editing ? 'Begrip bewerken' : 'Nieuw begrip' }}
      </v-card-title>
      <v-card-text>
        <v-text-field
          v-model="form.term"
          label="Begrip"
          autofocus
          :error-messages="termError"
        />
        <v-textarea
          v-model="form.definition"
          label="Uitleg"
          rows="4"
          auto-grow
          hint="Eén alinea; regeleinden worden spaties."
          persistent-hint
        />
      </v-card-text>
      <v-card-actions class="justify-end">
        <button
          type="button"
          class="ar-button ar-button--secondary"
          @click="showEdit = false"
        >
          Annuleren
        </button>
        <button
          type="button"
          class="ar-button ar-button--primary"
          :disabled="
            busy || !!termError || !form.term.trim() || !form.definition.trim()
          "
          @click="onSave"
        >
          Opslaan
        </button>
      </v-card-actions>
    </v-card>
  </v-dialog>

  <algreg-warning-dialog
    v-model="showDelete"
    title="Begrip verwijderen?"
    @confirmed="onDelete"
  >
    “{{ deleting?.term }}” verdwijnt direct uit de woordenlijst op de site.
  </algreg-warning-dialog>
</template>

<script setup lang="ts">
import AlgregWarningDialog from '@/components/AlgregWarningDialog.vue'
import ArBreadcrumb from '@/components/ui/ArBreadcrumb.vue'
import ArIcon from '@/components/ui/ArIcon.vue'
import {
  createGlossaryTerm,
  deleteGlossaryTerm,
  getGlossaryTerms,
  updateGlossaryTerm,
} from '@/services/ak-pages'
import { useSnackbarStore, SnackbarTheme } from '@/store/snackbar'
import type { AkGlossaryTerm } from '@/types/ak'

const snackbar = useSnackbarStore()

const terms = ref<AkGlossaryTerm[]>([])
const loading = ref(true)
const busy = ref(false)
const search = ref('')
const showEdit = ref(false)
const showDelete = ref(false)
const editing = ref<AkGlossaryTerm | null>(null)
const deleting = ref<AkGlossaryTerm | null>(null)
const form = reactive({ term: '', definition: '' })

const headers = [
  { title: 'Begrip', key: 'term', width: '14rem' },
  { title: 'Uitleg', key: 'definition', sortable: false },
  { title: 'Actie', key: 'actions', sortable: false, width: '14rem' },
]

const filtered = computed(() => {
  const query = search.value.trim().toLocaleLowerCase('nl')
  if (!query) return terms.value
  return terms.value.filter((term) =>
    `${term.term} ${term.definition}`.toLocaleLowerCase('nl').includes(query)
  )
})

const termError = computed(() =>
  /[[\]]/.test(form.term) ? 'Een begrip mag geen [ of ] bevatten.' : ''
)

function errorMessage(error: unknown, fallback: string): string {
  const status = (error as { status?: number })?.status
  if (status === 409) return 'Dit begrip staat al in de woordenlijst.'
  if (status === 422) {
    return 'Niet opgeslagen: vul begrip en uitleg in, en gebruik geen [ of ] in het begrip.'
  }
  return fallback
}

async function load() {
  try {
    terms.value = (await getGlossaryTerms()).data
  } catch {
    snackbar.add({
      message: 'De woordenlijst kon niet worden geladen.',
      theme: SnackbarTheme.error,
    })
  } finally {
    loading.value = false
  }
}

function openEdit(term: AkGlossaryTerm | null) {
  editing.value = term
  form.term = term?.term ?? ''
  form.definition = term?.definition ?? ''
  showEdit.value = true
}

async function onSave() {
  busy.value = true
  const payload = { term: form.term.trim(), definition: form.definition.trim() }
  try {
    if (editing.value) {
      await updateGlossaryTerm(editing.value.id, payload)
    } else {
      await createGlossaryTerm(payload)
    }
    showEdit.value = false
    await load()
    snackbar.add({
      message: `“${payload.term}” opgeslagen.`,
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Opslaan is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    busy.value = false
  }
}

function askDelete(term: AkGlossaryTerm) {
  deleting.value = term
  showDelete.value = true
}

async function onDelete() {
  if (!deleting.value) return
  const { id, term } = deleting.value
  try {
    await deleteGlossaryTerm(id)
    await load()
    snackbar.add({
      message: `“${term}” verwijderd.`,
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Verwijderen is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    deleting.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.glossary-search {
  margin-bottom: var(--ar-space-4);
}

.glossary-actions {
  display: flex;
  gap: var(--ar-space-1);
}
</style>
