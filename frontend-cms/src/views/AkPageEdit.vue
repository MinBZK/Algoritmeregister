<template>
  <p v-if="loading">Bezig met laden…</p>

  <template v-else-if="page">
    <ArBreadcrumb :items="breadcrumbItems" />

    <div class="ar-pageheader">
      <div>
        <h1 tabindex="-1">{{ form.title || page.slug }}</h1>
        <div class="ar-pageheader__meta">
          <span class="ar-path">{{ page.path }}</span>
          <ArPageType :type="page.page_type" />
          <ArStatus :variant="pageStatus.variant" :label="pageStatus.label" />
        </div>
      </div>
      <div class="ar-pageheader__actions">
        <router-link
          :to="{ name: 'ak-pages' }"
          class="ar-button ar-button--ghost"
        >
          <ArIcon name="arrow-left" />
          Terug
        </router-link>
        <!-- Opens the editor's current text, saved or not, in the real
             public page layout (see onSitePreview). -->
        <button
          type="button"
          class="ar-button ar-button--secondary"
          :class="{ 'is-loading': openingSitePreview }"
          :disabled="openingSitePreview"
          @click="onSitePreview"
        >
          <ArIcon name="external" />
          Bekijk op de site
        </button>
      </div>
    </div>

    <ArTabs v-model="tab" :tabs="tabs" label="Onderdelen van deze pagina">
      <template #inhoud>
        <div class="ar-editor">
          <div>
            <div class="ar-field">
              <label class="ar-field__label" for="ak-title">Titel</label>
              <input
                id="ak-title"
                v-model="form.title"
                class="ar-input"
                @input="editor.markDirty()"
              />
              <p class="ar-field__hint">
                Verschijnt als kop op de pagina en als tegeltitel op de
                bovenliggende pagina.
              </p>
            </div>

            <label class="ar-field__label" for="ak-body">Inhoud</label>
            <div class="ar-composer">
              <!-- mousedown.prevent keeps the caret in the textarea, so each
                   button acts on the text the editor just selected. -->
              <div
                class="ar-composer__toolbar"
                role="toolbar"
                aria-label="Opmaak"
                aria-controls="ak-body"
              >
                <button
                  v-for="tool in formatTools"
                  :key="tool.label"
                  type="button"
                  class="ar-iconbutton"
                  :aria-label="tool.label"
                  :title="tool.label"
                  @mousedown.prevent
                  @click="tool.run()"
                >
                  <ArIcon :name="tool.icon" />
                </button>
                <router-link
                  class="ar-button ar-button--ghost ar-button--sm"
                  :to="{
                    name: 'media',
                    query: {
                      from: 'ak-page-edit',
                      fromId: String(page.id),
                      fromTitle: form.title || page.slug,
                    },
                  }"
                >
                  Media beheren
                </router-link>
                <span class="ar-composer__format">Markdown</span>
              </div>
              <textarea
                id="ak-body"
                ref="bodyField"
                v-model="form.body"
                class="ar-composer__area"
                spellcheck="false"
                aria-describedby="ak-body-hint"
                @input="editor.markDirty()"
              ></textarea>
            </div>
            <p id="ak-body-hint" class="ar-field__hint">
              Admonities en expanders typt u als tekst, bijvoorbeeld
              <code>!!! example</code>.
            </p>

            <AkTableBlocks
              ref="tableBlocks"
              :page-id="page.id"
              :body="form.body"
              :terms="taxonomyTerms"
              :pages="allPages"
              :page-allows-export="page.allow_excel_export"
              @update:body="onTableBlocksChange"
              @insert="insertMarkdown"
              @show-metadata="tab = 'metadata'"
            />
          </div>

          <aside aria-label="Publiceren">
            <div class="ar-panel">
              <p class="ar-panel__title">Status</p>
              <p class="panel-headline">{{ pageStatus.label }}</p>
              <p class="panel-detail">{{ statusDetail }}</p>
              <output v-if="editor.unsavedChanges" class="ar-dirty">
                Niet-opgeslagen wijzigingen
              </output>

              <div class="ar-field panel-comment">
                <label class="ar-field__label" for="ak-edit-comment">
                  Toelichting bij deze wijziging
                </label>
                <input
                  id="ak-edit-comment"
                  v-model="form.edit_comment"
                  class="ar-input"
                  maxlength="1024"
                  placeholder="Optioneel"
                />
              </div>
              <div class="ar-panel__actions">
                <button
                  type="button"
                  class="ar-button ar-button--primary ar-button--block"
                  :aria-disabled="!canPublish || saving"
                  :aria-describedby="canPublish ? undefined : 'ak-actions-hint'"
                  @click="canPublish && !saving && onPublishClick()"
                >
                  Publiceren
                </button>
                <button
                  type="button"
                  class="ar-button ar-button--secondary ar-button--block"
                  :class="{ 'is-loading': saving }"
                  :aria-disabled="!canSave || saving"
                  :aria-describedby="canSave ? undefined : 'ak-actions-hint'"
                  @click="canSave && !saving && onSave()"
                >
                  Concept opslaan
                </button>
              </div>
              <p
                v-if="actionsHint"
                id="ak-actions-hint"
                class="ar-field__hint panel-hint"
              >
                {{ actionsHint }}
              </p>
            </div>

            <div v-if="recentRevisions.length > 0" class="ar-panel">
              <p class="ar-panel__title">Recente versies</p>
              <ul class="ar-timeline">
                <li
                  v-for="revision in recentRevisions"
                  :key="revision.id"
                  :class="{ 'is-current': revision.is_published }"
                >
                  <p class="ar-timeline__label">
                    Versie {{ revision.revision_number }}
                    <template v-if="revision.is_published">— live</template>
                  </p>
                  <p class="ar-timeline__meta">
                    {{ formatShortDate(revision.create_dt) }},
                    {{ revision.edited_by || 'onbekend' }}
                  </p>
                  <p
                    v-if="revision.edit_comment"
                    class="ar-timeline__meta revision-note"
                  >
                    {{ revision.edit_comment }}
                  </p>
                </li>
              </ul>
            </div>

            <button
              type="button"
              class="ar-button ar-button--danger ar-button--block"
              :disabled="!page.published_revision_id || unpublishing"
              @click="onUnpublishClick"
            >
              <ArIcon name="eye-off" />
              Pagina depubliceren
            </button>
            <button
              type="button"
              class="ar-button ar-button--danger ar-button--block"
              :disabled="deleting"
              @click="onDeleteClick"
            >
              <ArIcon name="trash" />
              Pagina verwijderen
            </button>
          </aside>
        </div>
      </template>
      <template v-if="children.length > 0" #tegels>
        <div class="ar-notice">
          <ArIcon name="info" />
          <p>
            Deze tegels ziet de bezoeker op deze pagina. De tekst komt van de
            titel en de inhoud van de onderliggende pagina zelf — pas die aan om
            de tegel te wijzigen.
          </p>
        </div>
        <div class="ar-tiles">
          <article v-for="child in children" :key="child.id" class="ar-tile">
            <div class="ar-tile__head">
              <h3 class="ar-tile__title">{{ child.title || child.slug }}</h3>
              <ArStatus
                class="tile-status"
                v-bind="
                  publicationStatus(
                    child.is_published,
                    child.has_unpublished_changes
                  )
                "
              />
            </div>
            <p v-if="child.summary" class="ar-tile__body">
              {{ child.summary }}
            </p>
            <p v-else class="ar-tile__body tile-empty">
              Nog geen samenvatting — wordt automatisch afgeleid uit de inhoud
              zodra deze onderliggende pagina gepubliceerd is.
            </p>
            <div class="ar-tile__foot">
              <router-link
                class="ar-tile__link"
                :to="{ name: 'ak-page-edit', params: { pageId: child.id } }"
              >
                Bewerken
                <span class="ar-visually-hidden">
                  {{ child.title || child.slug }}
                </span>
                <ArIcon name="arrow-right" />
              </router-link>
              <span class="ar-tile__count">
                {{ formatShortDate(child.last_edited_dt) }}
              </span>
            </div>
          </article>
        </div>
      </template>

      <template #metadata>
        <div class="ar-notice">
          <ArIcon name="info" />
          <p>
            De slug en de plek in de boom wijzigt u via de paginaboom, niet
            hier: dat verandert de URL van deze pagina én van al haar
            onderliggende pagina's, en de paginaboom zorgt er meteen voor dat de
            oude URL's blijven werken.
          </p>
        </div>
        <div class="ar-panel metadata-panel">
          <p class="ar-panel__title">Soort</p>
          <p v-if="!canChangeType" class="ar-field__hint">
            Overzicht. Een nieuwe pagina hieronder wordt een
            {{ kindLabel(ownChildType).toLowerCase() }}.
          </p>
          <fieldset v-else class="page-kind">
            <legend class="ar-visually-hidden">Soort pagina</legend>
            <label
              v-for="(kind, type) in PAGE_KINDS"
              :key="type"
              class="ar-check page-kind__option"
            >
              <input
                v-model="selectedType"
                type="radio"
                name="page-kind"
                :value="type"
                :aria-describedby="`page-kind-${type}`"
              />
              <span>
                {{ kind.label }}
                <span :id="`page-kind-${type}`" class="ar-field__hint">
                  {{ kind.effect }}
                </span>
              </span>
            </label>
          </fieldset>
          <template v-if="typeChanging">
            <AkTypeChangePreview
              ref="typePreview"
              :page-id="page.id"
              :to-type="selectedType as AkChangeablePageType"
              :urn="metadata.urn"
            />
            <p v-if="isTableItemType(selectedType)" class="ar-field__hint">
              Na opslaan kiest u hier de Code en Classificatie voor de nieuwe
              soort.
            </p>
          </template>
        </div>
        <div
          v-if="isTableItem && !typeChanging"
          class="ar-panel metadata-panel"
        >
          <p class="ar-panel__title">Code</p>
          <div class="ar-field">
            <label class="ar-field__label" for="ak-urn">Code (URN)</label>
            <input
              id="ak-urn"
              ref="urnInput"
              v-model="metadata.urn"
              class="ar-input"
              placeholder="urn:nl:ak:ver:aia-01"
              aria-describedby="ak-urn-in-use ak-urn-hint"
              :aria-invalid="urnInUseBy || urnRefusedNow ? 'true' : undefined"
            />
            <p
              id="ak-urn-in-use"
              class="ar-field__error urn-in-use"
              aria-live="polite"
            >
              <template v-if="urnInUseBy">
                De code <code>{{ metadata.urn.trim() }}</code> is al in gebruik
                bij “{{ urnInUseBy.title || urnInUseBy.path }}”. Kies een andere
                code.
              </template>
              <template v-else-if="urnRefusedNow">
                De code <code>{{ metadata.urn.trim() }}</code> is al in gebruik
                bij een andere pagina. Kies een andere code.
              </template>
            </p>
            <p id="ak-urn-hint" class="ar-field__hint">
              De afkorting na de laatste dubbele punt bepaalt bij een vereiste
              de kolom Wetgeving, bijvoorbeeld <code>aia</code> voor de
              AI-verordening en <code>avg</code> voor de AVG.
              <template v-if="urnPageType">
                Gebruik <strong>Kies afkorting</strong> voor de beschikbare
                afkortingen.
              </template>
            </p>
            <button
              v-if="urnPageType"
              type="button"
              class="ar-button ar-button--secondary ar-button--sm urn-pick"
              @click="showUrnPicker = true"
            >
              <ArIcon name="list" />
              Kies afkorting
            </button>
          </div>
        </div>
        <div class="ar-panel metadata-panel">
          <p class="ar-panel__title">Weergave op de site</p>
          <label class="ar-check">
            <input v-model="metadata.in_navigation" type="checkbox" />
            Tonen in de zijbalk-navigatie
          </label>
          <label class="ar-check">
            <input v-model="metadata.hide_toc" type="checkbox" />
            Inhoudsopgave verbergen op deze pagina
          </label>
          <label class="ar-check">
            <input v-model="metadata.hide_path" type="checkbox" />
            Broodkruimelpad verbergen op deze pagina
          </label>
          <label class="ar-check">
            <input v-model="metadata.hide_navigation" type="checkbox" />
            Navigatiekolom verbergen op deze pagina
          </label>
        </div>
        <AkClassificationCard
          v-if="isTableItem && !typeChanging"
          ref="classificationCard"
          :page-id="page.id"
          :pages="allPages"
          :is-published="page.published_revision_id !== null"
        />

        <button
          type="button"
          class="ar-button ar-button--primary metadata-save"
          :class="{ 'is-loading': savingMetadata }"
          :disabled="savingMetadata"
          @click="onSaveMetadata"
        >
          Opslaan
        </button>
      </template>

      <template #revisies>
        <p v-if="revisions.length === 0" class="ar-empty">Nog geen revisies.</p>
        <template v-else>
          <div class="ar-notice">
            <ArIcon name="info" />
            <p>
              Haal een oudere versie op om de tekst te bekijken of te
              herstellen. De tekst komt dan in het tabblad "Inhoud" te staan als
              een nog niet-opgeslagen concept — u kiest daarna zelf of u dat
              concept opslaat, publiceert, of laat voor wat het is.
            </p>
          </div>
          <v-data-table
            :headers="revisionHeaders"
            :items="revisions"
            :items-per-page="10"
            :items-per-page-options="[10, 50, 100]"
            :hide-default-footer="revisions.length <= 10"
          >
            <template #[`item.edited_by`]="{ item }">
              {{ item.edited_by || '—' }}
            </template>
            <template #[`item.edit_comment`]="{ item }">
              <span class="revision-note">{{ item.edit_comment || '—' }}</span>
            </template>
            <template #[`item.create_dt`]="{ item }">
              {{ formatDateTime(item.create_dt) }}
            </template>
            <template #[`item.is_published`]="{ item }">
              <ArStatus
                :variant="item.is_published ? 'live' : 'offline'"
                :label="item.is_published ? 'Live' : 'Concept'"
              />
            </template>
            <template #[`item.actions`]="{ item }">
              <button
                type="button"
                class="ar-button ar-button--secondary ar-button--sm"
                :disabled="retrievingRevisionId === item.id"
                @click="retrieveRevision(item)"
              >
                Ophalen in concept
              </button>
            </template>
          </v-data-table>
        </template>
      </template>
    </ArTabs>

    <ak-asset-picker v-model="showAssetPicker" @insert="insertMarkdown" />

    <ak-urn-code-picker
      v-if="urnPageType"
      v-model="showUrnPicker"
      :page-type="urnPageType"
      @choose="onUrnPicked"
    />

    <algreg-warning-dialog
      v-model="showUrnReplaceDialog"
      title="Code vervangen?"
      @confirmed="replaceUrn"
    >
      <span v-if="pendingUrn">
        <code>{{ metadata.urn }}</code> wordt <code>{{ pendingUrn }}</code
        >.<template v-if="page?.published_revision_id">
          Deze pagina is gepubliceerd: zoekresultaten en links met de oude code
          kloppen daarna mogelijk niet meer.</template
        >
        De wijziging wordt bewaard als u op Opslaan klikt.
      </span>
    </algreg-warning-dialog>

    <algreg-warning-dialog
      v-model="showTypeDialog"
      title="Soort wijzigen?"
      @confirmed="saveMetadata"
    >
      <span v-if="page">
        {{ form.title || page.slug }} wordt een
        {{ kindLabel(selectedType).toLowerCase() }}.
        <template v-if="page.published_revision_id">
          De pagina is gepubliceerd: dit is direct zichtbaar op de site.
        </template>
        Wat er vervalt, staat onder Soort op het tabblad Metadata.
      </span>
    </algreg-warning-dialog>

    <algreg-warning-dialog
      v-model="showLeaveDialog"
      title="U heeft niet-opgeslagen wijzigingen."
      @confirmed="confirmNavigation"
    >
      Deze pagina verlaten of een andere versie ophalen overschrijft uw huidige,
      niet-opgeslagen tekst.
    </algreg-warning-dialog>

    <algreg-warning-dialog
      v-model="showPublishDialog"
      title="Publiceren is direct zichtbaar."
      @confirmed="onPublish"
    >
      Deze versie komt meteen op de publieke site te staan.
    </algreg-warning-dialog>

    <algreg-warning-dialog
      v-model="showDeleteDialog"
      title="Verwijderen kan niet ongedaan worden gemaakt."
      @confirmed="onDelete"
    >
      <span v-if="deletePreview">
        <strong>{{ deletePreview.title || deletePreview.path }}</strong> wordt
        verwijderd<template v-if="deletePreview.descendant_count > 0">
          , samen met {{ deletePreview.descendant_count }} onderliggende
          pagina('s)</template
        >. Ook de revisiehistorie verdwijnt. Wilt u de pagina alleen offline
        halen, kies dan "Pagina depubliceren".
      </span>
    </algreg-warning-dialog>

    <algreg-warning-dialog
      v-model="showUnpublishDialog"
      title="Depubliceren is direct zichtbaar."
      @confirmed="onUnpublish"
    >
      Deze pagina gaat direct offline en is niet meer te zien op de publieke
      site.
      <template
        v-if="
          unpublishPreview && unpublishPreview.published_descendant_count > 0
        "
      >
        <br /><br />
        Deze pagina heeft
        {{ unpublishPreview.published_descendant_count }}
        onderliggende pagina('s) die nu live staan — die gaan hierbij ook
        offline.
      </template>
      Niets wordt verwijderd: alle inhoud blijft bewaard en kan later opnieuw
      gepubliceerd worden.
    </algreg-warning-dialog>
  </template>
</template>

<script setup lang="ts">
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import AkAssetPicker from '@/components/AkAssetPicker.vue'
import AkClassificationCard from '@/components/AkClassificationCard.vue'
import AkTableBlocks from '@/components/AkTableBlocks.vue'
import AkTypeChangePreview from '@/components/AkTypeChangePreview.vue'
import AkUrnCodePicker from '@/components/AkUrnCodePicker.vue'
import AlgregWarningDialog from '@/components/AlgregWarningDialog.vue'
import ArBreadcrumb, {
  type BreadcrumbItem,
} from '@/components/ui/ArBreadcrumb.vue'
import ArIcon from '@/components/ui/ArIcon.vue'
import ArPageType from '@/components/ui/ArPageType.vue'
import ArStatus from '@/components/ui/ArStatus.vue'
import ArTabs from '@/components/ui/ArTabs.vue'
import type { IconName } from '@/components/ui/icons'
import {
  indentSelection,
  insertAtCursor,
  prefixLines,
  wrapSelection,
  type IndentResult,
} from '@/composables/useAkAssets'
import {
  getPage,
  getPages,
  getRevision,
  getRevisions,
  getTaxonomy,
  deletePage,
  getDeletePreview,
  getUnpublishPreview,
  createPreviewLink,
  publishRevision,
  saveRevision,
  unpublishPage,
  updateMetadata,
} from '@/services/ak-pages'
import { useAkEditorStore } from '@/store/ak-editor'
import { useSnackbarStore, SnackbarTheme } from '@/store/snackbar'
import { formatDateTime, formatShortDate } from '@/utils/formatDate'
import {
  publicationStatus,
  type PublicationStatus,
} from '@/utils/publicationStatus'
import type {
  AkChangeablePageType,
  AkPageCmsTreeNode,
  AkPageForEditing,
  AkPageRevisionSummary,
  AkPageDeletePreview,
  AkPageUnpublishPreview,
  AkTableItemType,
  AkTaxonomyTerm,
  AkUrnCode,
  AkUrnPageType,
} from '@/types/ak'
import {
  ITEM_LABELS,
  PAGE_KINDS,
  isTableItemType,
  kindLabel,
} from '@/utils/ak-blocks'
import { isUrnConflict, pickDecision, urnOwner } from '@/utils/ak-urn'

const route = useRoute()
const router = useRouter()
const snackbar = useSnackbarStore()
const editor = useAkEditorStore()

let pageId = Number(route.params.pageId)

const page = ref<AkPageForEditing | null>(null)
const revisions = ref<AkPageRevisionSummary[]>([])
const allPages = ref<AkPageCmsTreeNode[]>([])
const children = ref<AkPageCmsTreeNode[]>([])
const loading = ref(true)
const saving = ref(false)
const savingMetadata = ref(false)
const openingSitePreview = ref(false)
const retrievingRevisionId = ref<number | null>(null)
const tab = ref('inhoud')
const showLeaveDialog = ref(false)
const showPublishDialog = ref(false)
const publishTargetId = ref<number | null>(null)
const showUnpublishDialog = ref(false)
const showAssetPicker = ref(false)
const showUrnPicker = ref(false)
const showUrnReplaceDialog = ref(false)
const pendingUrn = ref<string | null>(null)
const urnInput = useTemplateRef<HTMLInputElement>('urnInput')
const bodyField = useTemplateRef<HTMLTextAreaElement>('bodyField')
const unpublishPreview = ref<AkPageUnpublishPreview | null>(null)
const unpublishing = ref(false)
const showDeleteDialog = ref(false)
const deletePreview = ref<AkPageDeletePreview | null>(null)
const deleting = ref(false)
const taxonomyTerms = ref<AkTaxonomyTerm[]>([])
const tableBlocks =
  useTemplateRef<InstanceType<typeof AkTableBlocks>>('tableBlocks')
const classificationCard =
  useTemplateRef<InstanceType<typeof AkClassificationCard>>(
    'classificationCard'
  )

const form = reactive({ title: '', body: '', edit_comment: '' })
// Not editable anywhere in the CMS (see the "Tegels" tab), but must still
// travel with whatever content is currently loaded in the form -- normally
// that's the latest revision's own summary/toelichting, but after
// `retrieveRevision` it has to be the *retrieved* revision's instead, or
// saving would silently reattach a stale summary to the restored text.
const loadedSummary = ref<string | null>(null)
const loadedToelichting = ref<string | null>(null)
const metadata = reactive({
  urn: '',
  in_navigation: true,
  hide_navigation: false,
  hide_toc: false,
  hide_path: false,
})

const isTableItem = computed(() => isTableItemType(page.value?.page_type ?? ''))

const selectedType = ref('')
const showTypeDialog = ref(false)
const typePreview =
  useTemplateRef<InstanceType<typeof AkTypeChangePreview>>('typePreview')
const canChangeType = computed(
  () => !!page.value && page.value.page_type in PAGE_KINDS
)
const typeChanging = computed(
  () => canChangeType.value && selectedType.value !== page.value?.page_type
)
const ownChildType = computed(
  () => allPages.value.find((node) => node.id === pageId)?.child_type ?? 'PAGE'
)
watch(selectedType, (type) => {
  if (!page.value) return
  metadata.in_navigation =
    type === page.value.page_type
      ? page.value.in_navigation
      : !isTableItemType(type)
})
const urnPageType = computed<AkUrnPageType | null>(() => {
  const type = page.value?.page_type
  return type === 'VEREISTE' || type === 'MAATREGEL' ? type : null
})

const urnInUseBy = computed(() =>
  urnOwner(metadata.urn, allPages.value, pageId)
)
const URN_REFUSED =
  'Niet opgeslagen: deze code is al in gebruik bij een andere pagina. Kies een andere code.'
const urnRefused = ref<string | null>(null)
const urnRefusedNow = computed(
  () => urnRefused.value !== null && urnRefused.value === metadata.urn.trim()
)

async function onUrnRefused() {
  urnRefused.value = metadata.urn.trim()
  snackbar.add({
    message: URN_REFUSED,
    theme: SnackbarTheme.error,
    duration: 0,
  })
  await getPages()
    .then((response) => {
      allPages.value = response.data
    })
    .catch(() => undefined)
  focusUrnInput()
}

function onUrnPicked(code: AkUrnCode) {
  const decision = pickDecision(metadata.urn, code.code)
  if (decision === 'confirm') {
    pendingUrn.value = code.next_urn
    showUrnReplaceDialog.value = true
    return
  }
  if (decision === 'fill') metadata.urn = code.next_urn
  else
    snackbar.add({
      message: `De code gebruikt de afkorting ${code.code} al.`,
      theme: SnackbarTheme.success,
    })
  focusUrnInput()
}

function replaceUrn() {
  if (pendingUrn.value) metadata.urn = pendingUrn.value
  pendingUrn.value = null
  focusUrnInput()
}

function focusUrnInput() {
  nextTick(() => urnInput.value?.focus())
}

const latestNumber = computed(
  () => page.value?.latest_revision?.revision_number ?? 0
)
const latestRevisionId = computed(() => page.value?.latest_revision?.id ?? null)
// Something to save: text that is not stored yet. Something to publish:
// unsaved text (Publiceren saves it first) or a stored concept that is not live.
const canSave = computed(() => editor.unsavedChanges)
const canPublish = computed(
  () =>
    latestRevisionId.value !== null &&
    (editor.unsavedChanges || hasNewerDraft.value)
)
const actionsHint = computed(() => {
  if (canSave.value) return ''
  return canPublish.value
    ? 'Het opgeslagen concept staat klaar om te publiceren; er zijn geen nieuwe wijzigingen om op te slaan.'
    : 'Geen wijzigingen om op te slaan of te publiceren. Pas de inhoud aan of haal een oudere versie op onder Revisies.'
})

const hasNewerDraft = computed(
  () =>
    page.value !== null &&
    page.value.latest_revision !== null &&
    page.value.latest_revision.id !== page.value.published_revision_id
)

// Ancestors resolved from the tree fetched alongside this page (needed for
// the Tegels tab anyway), not from `page.path` -- the path is just a display
// string, it doesn't carry the ids a router-link needs. The current page
// itself comes last, without a link.
const breadcrumbItems = computed<BreadcrumbItem[]>(() => {
  if (!page.value) return []
  const byId = new Map(allPages.value.map((node) => [node.id, node]))
  const ancestors: BreadcrumbItem[] = []
  let parentId = page.value.parent_id
  while (parentId !== null) {
    const parent = byId.get(parentId)
    if (!parent) break
    ancestors.unshift({
      label: parent.title || parent.slug,
      to: { name: 'ak-page-edit', params: { pageId: parent.id } },
    })
    parentId = parent.parent_id
  }
  return [
    { label: "Pagina's", to: { name: 'ak-pages' } },
    ...ancestors,
    { label: form.title || page.value.slug },
  ]
})

const tabs = computed(() => [
  { value: 'inhoud', label: 'Inhoud' },
  ...(children.value.length > 0 ? [{ value: 'tegels', label: 'Tegels' }] : []),
  { value: 'metadata', label: 'Metadata' },
  { value: 'revisies', label: 'Revisies' },
])

const pageStatus = computed<PublicationStatus>(() => {
  const current = page.value
  if (!current?.published_revision_id) {
    return { variant: 'offline', label: 'Nooit gepubliceerd' }
  }
  if (hasNewerDraft.value) {
    return {
      variant: 'draft',
      label: `Concept (versie ${latestNumber.value}) staat klaar; versie ${current.published_revision_number} is live`,
    }
  }
  return {
    variant: 'live',
    label: `Versie ${current.published_revision_number} is live`,
  }
})

const statusDetail = computed(() => {
  if (!page.value?.published_revision_id) {
    return 'Nog niet zichtbaar voor bezoekers.'
  }
  return hasNewerDraft.value
    ? 'Er staan opgeslagen wijzigingen klaar die nog niet live zijn.'
    : 'Geen openstaande wijzigingen.'
})

// list_revisions() returns newest first.
const recentRevisions = computed(() => revisions.value.slice(0, 3))

function errorMessage(error: unknown, fallback: string): string {
  return typeof error === 'object' && error !== null && 'data' in error
    ? String(error.data)
    : fallback
}

const revisionHeaders = [
  { title: 'Versie', key: 'revision_number' },
  { title: 'Titel', key: 'title' },
  { title: 'Toelichting', key: 'edit_comment', sortable: false },
  { title: 'Bewerkt door', key: 'edited_by' },
  { title: 'Datum', key: 'create_dt' },
  { title: 'Status', key: 'is_published' },
  { title: 'Actie', key: 'actions', sortable: false },
]

// Each save refreshes only what it stored: reloading the whole form after a
// Metadata save used to throw away unsaved text on Inhoud, and the other way
// round.
async function refresh() {
  const [pageResponse, revisionResponse, treeResponse] = await Promise.all([
    getPage(pageId),
    getRevisions(pageId),
    getPages(),
  ])
  if (taxonomyTerms.value.length === 0) {
    taxonomyTerms.value = (await getTaxonomy()).data
  }
  page.value = pageResponse.data
  revisions.value = revisionResponse.data
  allPages.value = treeResponse.data
  children.value = treeResponse.data
    .filter((node) => node.parent_id === pageId)
    .sort((a, b) => a.position - b.position || a.id - b.id)
}

function fillText() {
  const latest = page.value?.latest_revision
  form.title = latest?.title ?? ''
  form.body = latest?.body ?? ''
  form.edit_comment = ''
  loadedSummary.value = latest?.summary ?? null
  loadedToelichting.value = latest?.toelichting ?? null
  editor.markClean()
}

function fillMetadata() {
  if (!page.value) return
  metadata.urn = page.value.urn ?? ''
  metadata.in_navigation = page.value.in_navigation
  metadata.hide_navigation = page.value.hide_navigation
  metadata.hide_toc = page.value.hide_toc
  metadata.hide_path = page.value.hide_path
  selectedType.value = page.value.page_type
}

async function load() {
  await refresh()
  fillText()
  fillMetadata()
}

// Only when a page is opened: reloading after a save keeps the editor on the
// tab they were working in.
function chooseInitialTab(requested: unknown) {
  if (requested === 'metadata') {
    tab.value = 'metadata'
    return
  }
  // A container page (e.g. "onderwerpen") has children but no body of its
  // own -- landing on "Inhoud" would show an empty editor. Send it straight
  // to "Tegels", where its actual content (the tiles) lives.
  tab.value = children.value.length > 0 && !form.body ? 'tegels' : 'inhoud'
}

async function onSave(): Promise<boolean> {
  if (!page.value) return false
  saving.value = true
  try {
    await saveRevision(pageId, {
      title: form.title,
      // Carried through unedited, not nulled: many of the 250 imported pages
      // already have a curated summary (frontmatter or a grid-card blurb),
      // and create_revision() has no "keep the old value" merge -- sending
      // null here would silently wipe that curated text on the next save.
      // The CMS has no field for editing this (see the "Tegels" tab); the
      // backend only derives a fallback from body_html when this is still
      // genuinely empty (_derive_tile_summary in crud/ak_page.py), e.g. for a
      // brand-new page that never had one. Read from `loadedSummary`/
      // `loadedToelichting` rather than `page.value.latest_revision` so a
      // retrieved older revision's own summary travels with it instead of
      // reattaching whatever the previous latest revision happened to have.
      summary: loadedSummary.value,
      toelichting: loadedToelichting.value,
      body: form.body,
      edit_comment: form.edit_comment || null,
      base_revision_number: latestNumber.value,
    })
    await refresh()
    fillText()
    snackbar.add({
      message:
        'Concept opgeslagen. De bezoeker ziet nog de gepubliceerde versie.',
      theme: SnackbarTheme.success,
    })
    return true
  } catch (error: unknown) {
    // 409 means another editor saved first. The editor's text is deliberately
    // left in the textarea -- discarding it here would lose exactly the work
    // the conflict check exists to protect.
    const status = (error as { status?: number })?.status
    snackbar.add({
      message:
        status === 409
          ? 'Iemand anders heeft deze pagina intussen opgeslagen. Uw tekst staat er nog; ' +
            'open de pagina opnieuw in een tweede tabblad om de versies te vergelijken.'
          : errorMessage(error, 'Opslaan is mislukt.'),
      theme: SnackbarTheme.error,
    })
    return false
  } finally {
    saving.value = false
  }
}

/**
 * The bottom-bar "Publiceren" button. Fixed a real bug: it used to call
 * `askPublish(latestRevisionId!)` directly, which is the id of the last
 * *saved* revision -- unaware of anything still sitting unsaved in the
 * textarea. Clicking Publiceren without clicking "Concept opslaan" first
 * therefore republished the old, already-live revision: the API call
 * succeeded (hence the green "Gepubliceerd" message), but the new text was
 * never sent anywhere, and the reload after publish wiped it back out of the
 * form. This saves first whenever there are unsaved changes, so Publiceren
 * always publishes what's actually on screen.
 */
async function onPublishClick() {
  if (!page.value) return
  if (editor.unsavedChanges) {
    const saved = await onSave()
    if (!saved) return
  }
  if (!latestRevisionId.value) return
  askPublish(latestRevisionId.value)
}

function savedMetadataMessage(newType: AkChangeablePageType | null): string {
  const current = page.value
  if (newType && isTableItemType(newType)) {
    return `Opgeslagen. Dit is nu een ${kindLabel(newType).toLowerCase()}; kies hieronder de Code en Classificatie.`
  }
  if (newType) return 'Opgeslagen. Dit is nu een gewone pagina.'
  if (!current || !isTableItem.value) return 'Opgeslagen.'
  if (current.published_revision_id) {
    return 'Opgeslagen. De tabellen op de site tonen dit nu.'
  }
  const item = ITEM_LABELS[current.page_type as AkTableItemType].thisItem
  return `Opgeslagen. ${item} staat pas in de tabellen na publiceren onder Inhoud.`
}

function onSaveMetadata() {
  if (!page.value) return
  const preview = typePreview.value
  const confirmFirst =
    typeChanging.value &&
    (page.value.published_revision_id !== null ||
      !preview?.preview ||
      preview.removesSomething)
  if (confirmFirst) {
    showTypeDialog.value = true
    return
  }
  saveMetadata()
}

async function saveMetadata() {
  if (!page.value) return
  if (snackbar.activeItem?.message === URN_REFUSED) snackbar.showNext()
  savingMetadata.value = true
  const newType = typeChanging.value
    ? (selectedType.value as AkChangeablePageType)
    : null
  try {
    await updateMetadata(pageId, {
      slug: page.value.slug,
      position: page.value.position,
      urn: metadata.urn.trim() || null,
      in_navigation: metadata.in_navigation,
      hide_navigation: metadata.hide_navigation,
      hide_toc: metadata.hide_toc,
      hide_path: metadata.hide_path,
      allow_excel_export: page.value.allow_excel_export,
      external_url: page.value.external_url,
      ...(newType && { page_type: newType }),
    })
  } catch (error: unknown) {
    savingMetadata.value = false
    if (isUrnConflict(error)) {
      await onUrnRefused()
      return
    }
    snackbar.add({
      message: errorMessage(error, 'Opslaan is mislukt.'),
      theme: SnackbarTheme.error,
    })
    return
  }
  try {
    await classificationCard.value?.save()
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(
        error,
        'De weergave en code zijn opgeslagen, maar de classificatie niet.'
      ),
      theme: SnackbarTheme.error,
    })
    savingMetadata.value = false
    return
  }
  snackbar.add({
    message: savedMetadataMessage(newType),
    theme: SnackbarTheme.success,
  })
  try {
    await refresh()
    fillMetadata()
  } catch {
    snackbar.add({
      message:
        'Opgeslagen, maar de pagina kon niet opnieuw worden geladen. Ververs de pagina.',
      theme: SnackbarTheme.error,
    })
  } finally {
    savingMetadata.value = false
  }
}

function onTableBlocksChange(body: string) {
  form.body = body
  editor.markDirty()
}

function bodyTextarea(): HTMLTextAreaElement | null {
  return bodyField.value
}

/**
 * Run a toolbar transform on the body at the current selection and put the
 * selection back where the transform says. Without an earlier caret the
 * textarea reports 0, so the edit simply lands at the start.
 */
function applyToBody(
  transform: (text: string, start: number, end: number) => IndentResult
) {
  const textarea = bodyTextarea()
  if (!textarea) return
  const result = transform(
    form.body,
    textarea.selectionStart ?? 0,
    textarea.selectionEnd ?? 0
  )
  form.body = result.text
  editor.markDirty()
  nextTick(() => {
    textarea.focus()
    textarea.setSelectionRange(result.selectionStart, result.selectionEnd)
  })
}

interface FormatTool {
  label: string
  icon: IconName
  run: () => void
}

const formatTools: FormatTool[] = [
  {
    label: 'Kop invoegen',
    icon: 'heading',
    run: () => applyToBody((t, a, b) => prefixLines(t, a, b, '## ')),
  },
  {
    label: 'Vet maken',
    icon: 'bold',
    run: () =>
      applyToBody((t, a, b) => wrapSelection(t, a, b, '**', '**', 'vet')),
  },
  {
    label: 'Opsomming invoegen',
    icon: 'list',
    run: () => applyToBody((t, a, b) => prefixLines(t, a, b, '* ')),
  },
  {
    label: 'Link invoegen',
    icon: 'link',
    run: () =>
      applyToBody((t, a, b) =>
        wrapSelection(t, a, b, '[', '](https://)', 'linktekst')
      ),
  },
  {
    label: 'Afbeelding invoegen',
    icon: 'image',
    run: () => {
      showAssetPicker.value = true
    },
  },
  {
    label: 'Tabel invoegen',
    icon: 'database',
    run: () => tableBlocks.value?.openNew(),
  },
  {
    label: 'Admonitie invoegen',
    icon: 'alert',
    run: () => insertMarkdown('!!! example "Titel"\n    Tekst'),
  },
  {
    label: 'Meer inspringen',
    icon: 'indent',
    run: () => changeIndent('in'),
  },
  {
    label: 'Minder inspringen',
    icon: 'outdent',
    run: () => changeIndent('out'),
  },
]

/** Four-space indent on the touched lines; see `indentSelection`. */
function changeIndent(direction: 'in' | 'out') {
  const textarea = bodyTextarea()
  if (!textarea) return

  // The buttons carry @mousedown.prevent so the caret is never handed over,
  // but a click before the field has ever been focused has no caret at all.
  if (document.activeElement !== textarea) {
    textarea.focus()
    snackbar.add({
      message:
        'Zet de cursor in de inhoud, of selecteer de regels die u wilt in- of uitspringen.',
      theme: SnackbarTheme.error,
    })
    return
  }

  const result = indentSelection(
    form.body,
    textarea.selectionStart ?? 0,
    textarea.selectionEnd ?? 0,
    direction
  )
  if (result.text === form.body) {
    snackbar.add({
      message:
        direction === 'out'
          ? 'Deze regels staan al helemaal links.'
          : 'Hier is niets om in te springen.',
      theme: SnackbarTheme.error,
    })
    return
  }

  form.body = result.text
  editor.markDirty()

  nextTick(() => {
    textarea.focus()
    textarea.setSelectionRange(result.selectionStart, result.selectionEnd)
  })
}

/**
 * Paste the picker's markdown into the body at the caret.
 *
 * Inserting at the caret rather than appending at the end is the whole point:
 * an image belongs next to the paragraph it illustrates, and a 22-row textarea
 * of migrated content is not something an editor wants to scroll and cut/paste
 * through. If the textarea lookup ever fails the snippet is appended instead,
 * which is worse but never loses it.
 */
function insertMarkdown(markdown: string) {
  const textarea = bodyTextarea()

  if (!textarea) {
    form.body = form.body ? `${form.body}\n\n${markdown}` : markdown
    editor.markDirty()
    return
  }

  const { text, cursor } = insertAtCursor(
    form.body,
    markdown,
    textarea.selectionStart ?? form.body.length,
    textarea.selectionEnd ?? form.body.length
  )
  form.body = text
  editor.markDirty()

  // After the v-model write has been flushed to the DOM, or the caret would be
  // placed in the pre-update text and jump.
  nextTick(() => {
    textarea.focus()
    textarea.setSelectionRange(cursor, cursor)
  })
}

/**
 * Open the editor's current text -- saved or not -- on the public site, in the
 * real page layout. Same idea as beheer's "Voorbeeld bekijken": a new tab on
 * a short-lived link. The tab is opened *before* the request, while this is
 * still the click handler; opened after the await, a popup blocker would
 * swallow it.
 */
async function onSitePreview() {
  const previewWindow = window.open('', '_blank')
  openingSitePreview.value = true
  try {
    const response = await createPreviewLink(pageId, {
      title: form.title,
      body: form.body,
    })
    if (previewWindow) {
      previewWindow.opener = null
      previewWindow.location.href = response.data.url
    } else {
      window.open(response.data.url, '_blank', 'noopener')
    }
  } catch (error: unknown) {
    previewWindow?.close()
    snackbar.add({
      message: errorMessage(error, 'Voorbeeld op website openen is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    openingSitePreview.value = false
  }
}

/**
 * Load a past revision's content into the "Inhoud" tab as an unsaved
 * concept -- it does not publish or save anything by itself. From there the
 * editor uses the normal "Concept opslaan"/"Publiceren" buttons, same as
 * after any other edit. Mirrors the "Vorige versie ophalen" flow in
 * frontend-beheer-2024 (VersionDrawer.vue), which loads into the form store
 * rather than acting immediately.
 */
async function retrieveRevision(revision: AkPageRevisionSummary) {
  const proceed = await confirmDiscardIfDirty()
  if (!proceed) return

  retrievingRevisionId.value = revision.id
  try {
    const response = await getRevision(pageId, revision.id)
    form.title = response.data.title
    form.body = response.data.body ?? ''
    form.edit_comment = `Teruggehaald uit versie ${revision.revision_number}`
    loadedSummary.value = response.data.summary
    loadedToelichting.value = response.data.toelichting
    editor.markDirty()
    tab.value = 'inhoud'
    snackbar.add({
      message: `Versie ${revision.revision_number} opgehaald als concept. Nog niet opgeslagen of gepubliceerd.`,
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Ophalen van deze versie is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    retrievingRevisionId.value = null
  }
}

function askPublish(revisionId: number) {
  publishTargetId.value = revisionId
  showPublishDialog.value = true
}

async function onPublish() {
  if (publishTargetId.value === null) return
  try {
    await publishRevision(pageId, publishTargetId.value)
    await refresh()
    snackbar.add({
      message: 'Gepubliceerd. Deze versie staat nu op de publieke site.',
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Publiceren is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    publishTargetId.value = null
  }
}

async function onDeleteClick() {
  try {
    deletePreview.value = (await getDeletePreview(pageId)).data
    showDeleteDialog.value = true
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Verwijderen voorbereiden is mislukt.'),
      theme: SnackbarTheme.error,
    })
  }
}

async function onDelete() {
  if (!deletePreview.value) return
  const removed = deletePreview.value.descendant_count + 1
  deleting.value = true
  try {
    await deletePage(pageId)
    // The page is gone, so there is nothing left to warn about leaving.
    editor.markClean()
    snackbar.add({
      message: `${removed} pagina('s) verwijderd.`,
      theme: SnackbarTheme.success,
    })
    await router.push({ name: 'ak-pages' })
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Verwijderen is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    deleting.value = false
    deletePreview.value = null
  }
}

/**
 * Fetches how many currently-live descendants would go offline before
 * showing the confirmation -- an unpublish always takes the whole subtree
 * with it (see `unpublish_subtree`'s docstring on the backend), so the
 * editor has to be told that up front, not discover it afterwards.
 */
async function onUnpublishClick() {
  if (!page.value) return
  try {
    const response = await getUnpublishPreview(pageId)
    unpublishPreview.value = response.data
    showUnpublishDialog.value = true
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Depubliceren voorbereiden is mislukt.'),
      theme: SnackbarTheme.error,
    })
  }
}

async function onUnpublish() {
  if (!page.value) return
  unpublishing.value = true
  try {
    await unpublishPage(pageId)
    await refresh()
    const descendantCount =
      unpublishPreview.value?.published_descendant_count ?? 0
    snackbar.add({
      message:
        descendantCount > 0
          ? `Gedepubliceerd, samen met ${descendantCount} onderliggende pagina('s) die nu offline zijn.`
          : 'Gedepubliceerd. Deze pagina staat niet meer op de publieke site.',
      theme: SnackbarTheme.success,
    })
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'Depubliceren is mislukt.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    unpublishing.value = false
    unpublishPreview.value = null
  }
}

// Same guard as frontend-beheer-2024/src/views/Organisation.vue:39-84.
let pendingNavigationResolve: ((value: boolean) => void) | null = null

const confirmNavigation = () => {
  if (pendingNavigationResolve) {
    pendingNavigationResolve(true)
    pendingNavigationResolve = null
    editor.markClean()
  }
}

function confirmDiscardIfDirty(): Promise<boolean> | boolean {
  if (!editor.unsavedChanges) return true
  return new Promise<boolean>((resolve) => {
    pendingNavigationResolve = resolve
    showLeaveDialog.value = true
    const unwatch = watch(showLeaveDialog, (isOpen) => {
      if (!isOpen && pendingNavigationResolve) {
        resolve(false)
        pendingNavigationResolve = null
        unwatch()
      }
    })
  })
}

onBeforeRouteLeave(() => confirmDiscardIfDirty())

// Navigating between two "ak-page-edit" routes (e.g. the Tegels tab's
// "Bewerken" links, or the tree view) reuses this component instance instead
// of remounting it, so onMounted's load() never re-fires on its own -- the
// page just keeps showing whatever was loaded first. Re-run it here instead.
onBeforeRouteUpdate(async (to) => {
  const proceed = await confirmDiscardIfDirty()
  if (!proceed) return false

  pageId = Number(to.params.pageId)
  loading.value = true
  try {
    await load()
    chooseInitialTab(to.query.tab)
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'De pagina kon niet worden geladen.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    loading.value = false
  }
  return true
})

const handleBeforeUnload = (event: BeforeUnloadEvent) => {
  event.preventDefault()
  event.returnValue = ''
}

watch(
  () => editor.unsavedChanges,
  (dirty) => {
    if (dirty) {
      window.addEventListener('beforeunload', handleBeforeUnload, {
        capture: true,
      })
    } else {
      window.removeEventListener('beforeunload', handleBeforeUnload, {
        capture: true,
      })
    }
  }
)

onUnmounted(() => {
  window.removeEventListener('beforeunload', handleBeforeUnload, {
    capture: true,
  })
  editor.markClean()
})

onMounted(async () => {
  try {
    await load()
    chooseInitialTab(route.query.tab)
  } catch (error: unknown) {
    snackbar.add({
      message: errorMessage(error, 'De pagina kon niet worden geladen.'),
      theme: SnackbarTheme.error,
    })
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.panel-headline {
  font-weight: var(--ar-weight-medium);
}

.panel-detail {
  font-size: var(--ar-size-13);
  color: var(--ar-text-muted);
}

.panel-hint {
  margin: var(--ar-space-2) 0 0;
}

.panel-comment {
  margin: var(--ar-space-4) 0 0;
}

.revision-note {
  overflow-wrap: anywhere;
}

.ar-composer__toolbar {
  flex-wrap: wrap;
}

.ar-composer__toolbar .ar-button {
  margin-left: var(--ar-space-2);
  text-decoration: none;
}

.tile-status {
  margin-left: auto;
}

.tile-empty {
  font-style: italic;
  color: var(--ar-text-subtle);
}

.metadata-save {
  margin-top: var(--ar-space-4);
}

.urn-in-use:empty {
  margin: 0;
}

.urn-pick {
  justify-self: start;
  margin-top: var(--ar-space-2);
}

.page-kind {
  display: grid;
  gap: var(--ar-space-2);
  margin: 0;
  padding: 0;
  border: 0;
}

.page-kind__option {
  align-items: flex-start;
}

.page-kind__option .ar-field__hint {
  display: block;
}

.metadata-panel {
  display: grid;
  gap: var(--ar-space-3);
  max-width: 38rem;
}

.ar-pageheader__actions .ar-button {
  text-decoration: none;
}
</style>
