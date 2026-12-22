<template>
  <div class="ar-notice type-preview" aria-live="polite">
    <ArIcon name="info" />
    <div>
      <p v-if="loading">Bezig met nagaan wat er verandert…</p>
      <p v-else-if="failed">Kon niet nagaan wat er verandert.</p>
      <template v-else-if="preview">
        <p>
          <strong>
            Van {{ kindLabel(preview.from_type).toLowerCase() }} naar
            {{ kindLabel(preview.to_type).toLowerCase() }}.
          </strong>
          <template v-if="preview.is_published">
            Dit is direct zichtbaar op de site.
          </template>
        </p>
        <ul class="type-preview__list">
          <li v-if="leavesTables">
            Verdwijnt uit alle {{ tablesOf(preview.from_type) }}.
          </li>
          <li v-if="joinsTables">
            Verschijnt in de {{ tablesOf(preview.to_type)
            }}<template v-if="!preview.is_published"
              >, zodra de pagina gepubliceerd is</template
            >.
          </li>
          <li
            v-if="preview.in_navigation_before !== preview.in_navigation_after"
          >
            {{
              preview.in_navigation_after
                ? 'Komt in de zijbalk-navigatie.'
                : 'Verdwijnt uit de zijbalk-navigatie.'
            }}
          </li>
          <li v-if="preview.parent_child_type_after && !leavingParent">
            Een nieuwe pagina onder “{{ preview.parent_title }}” wordt daarna
            een
            {{ kindLabel(preview.parent_child_type_after).toLowerCase() }} in
            plaats van een
            {{
              kindLabel(preview.parent_child_type_before ?? '').toLowerCase()
            }}.
          </li>
          <li v-if="preview.urn_cleared">
            De code <code>{{ preview.urn_cleared }}</code> vervalt.
          </li>
          <li v-if="preview.removed_terms.length">
            Deze labels vervallen:
            {{ preview.removed_terms.map((t) => t.label).join(', ') }}.
          </li>
          <li v-if="preview.removed_relations.length">
            Deze koppelingen vervallen:
            {{ titles(preview.removed_relations) }}.
          </li>
          <li v-if="preview.removed_incoming.length">
            Deze pagina's verwijzen er niet meer naar:
            {{ titles(preview.removed_incoming) }}.
          </li>
          <li v-if="preview.kept_incoming.length">
            Deze pagina's blijven ernaar verwijzen, nu als
            {{ kindLabel(preview.to_type).toLowerCase() }}:
            {{ titles(preview.kept_incoming) }}.
          </li>
        </ul>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import ArIcon from '@/components/ui/ArIcon.vue'
import { getTypeChangePreview } from '@/services/ak-pages'
import { PAGE_TYPE_LABELS, isTableItemType, kindLabel } from '@/utils/ak-blocks'
import type {
  AkChangeablePageType,
  AkLinkedPage,
  AkPageTypeChangePreview,
} from '@/types/ak'

const props = defineProps<{
  pageId: number
  toType: AkChangeablePageType
  leavingParent?: boolean
  urn?: string
}>()

const preview = ref<AkPageTypeChangePreview | null>(null)
const loading = ref(false)
const failed = ref(false)

const leavesTables = computed(
  () => !!preview.value && isTableItemType(preview.value.from_type)
)
const joinsTables = computed(
  () => !!preview.value && isTableItemType(preview.value.to_type)
)

const tablesOf = (type: string) =>
  isTableItemType(type)
    ? `${PAGE_TYPE_LABELS[type].toLowerCase()}tabellen`
    : 'tabellen'

const titles = (pages: AkLinkedPage[]) => pages.map((p) => p.title).join(', ')

const removesSomething = computed(
  () =>
    !!preview.value &&
    (preview.value.removed_terms.length > 0 ||
      preview.value.removed_relations.length > 0 ||
      preview.value.removed_incoming.length > 0 ||
      preview.value.urn_cleared !== null)
)

let latestRequest = 0

async function load() {
  const request = ++latestRequest
  loading.value = true
  failed.value = false
  preview.value = null
  try {
    const { data } = await getTypeChangePreview(
      props.pageId,
      props.toType,
      props.urn
    )
    if (request === latestRequest) preview.value = data
  } catch {
    if (request === latestRequest) failed.value = true
  } finally {
    if (request === latestRequest) loading.value = false
  }
}

watch(() => [props.pageId, props.toType, props.urn], load)
onMounted(load)

defineExpose({ preview, removesSomething })
</script>

<style scoped>
.type-preview {
  margin: var(--ar-space-3) 0 0;
}

.type-preview__list {
  margin: var(--ar-space-2) 0 0;
  padding-left: var(--ar-space-5);
}
</style>
