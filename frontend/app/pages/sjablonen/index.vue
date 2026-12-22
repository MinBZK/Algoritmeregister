<template>
  <div class="container row container--centered">
    <h1>{{ p('Sjablonen-overzicht.title') }}</h1>
    <p>
      {{ p('Sjablonen-overzicht.content') }}
      {{ t(`templates.totalTemplatesInfo`, { n: totalTemplates }) }}
    </p>
    <button
      class="button"
      :aria-expanded="
        templatesData.some((t) => t.isExpanded) ? 'true' : 'false'
      "
      @click="toggleOverview()"
    >
      {{ toggleLabel }}
    </button>
    <div class="bottom-margin tester">
      <SjablonenAccordionRows :templates-data="templatesData" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { Language } from '@/types/algoritme'
import type { SupplierWithOpen } from '@/types/sjablonen'
import templates from '@/services/templates'
const { p } = useTextLoader()
const { t } = useI18n()
const language = computed(() => Language.NLD)
const toggleLabel = computed(() =>
  templatesData.value.some((t) => t.isExpanded)
    ? t('templates.collapseOverview')
    : t('templates.expandOverview')
)

const templatesData = ref<SupplierWithOpen[]>([])
const totalTemplates = computed(
  () => templatesData.value.flatMap((s) => s.algorithm_descriptions).length
)

const fetchAllTemplates = async () => {
  return await templates.getAllTemplates(language.value)
}
const data = await fetchAllTemplates()
if (data) {
  templatesData.value = data.map((t) => ({
    ...t,
    isExpanded: false,
  }))
}

const toggleOverview = () => {
  const anyOpen = templatesData.value.some((t) => t.isExpanded)
  templatesData.value = templatesData.value.map((t) => ({
    ...t,
    isExpanded: !anyOpen,
  }))
}

useHead({ title: () => p('Sjablonen-overzicht.title-tag') })
providePageTitle({
  title: 'Sjablonen-overzicht.title-tag',
  labelType: 'text-loader-index',
})
</script>

<style scoped lang="scss">
.bottom-margin {
  padding-bottom: 2em;
}

@media (max-width: 768px) {
  .button {
    width: 100%;
    box-sizing: inherit;
  }
}
</style>
