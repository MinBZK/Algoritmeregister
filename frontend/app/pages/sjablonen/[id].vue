<template>
  <div>
    <div class="container row container--centered">
      <div class="header-card">
        <h1>{{ data?.name }}</h1>
        <GenericResultCard :algoritme="data!"></GenericResultCard>
      </div>
      <AlgoritmeAccordionRows
        v-if="isMobile"
        :accordion-properties="structuredAlgoritme"
      />
      <AlgoritmeTabsTable
        v-if="!isMobile"
        :tabs-table-properties="structuredAlgoritme"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { Language } from '@/types/algoritme'
import templates from '@/services/templates'
import type { TabsGrouping } from '@/types/layout'
import type { AlgorithmIn } from '@/types/apiStandard'
import type { AlgorithmDisplay, Algoritme } from '~~/types/algoritme'
import { textVersionMapping } from '~~/config/config'

const route = useRoute()
const { t } = useI18n()
const isMobile = useMobileBreakpoint().medium
const templateId = route.params.id as string
const language = computed(() => Language.NLD)

const { data } = await templates.getTemplate(language.value, templateId)

// WCAG 2.4.2: zonder titel heette elk sjabloon in het tabblad en de geschiedenis hetzelfde.
useHead({ title: data.value?.name })

const columnGrouping = ref<TabsGrouping[]>([])
const getGrouping = (version: string) => {
  const layoutVersion = 'v' + version.replace(/\./g, '_')
  const layout = getLayoutConfig(layoutVersion)
  columnGrouping.value = layout.tabsGrouping
}

const apiStandard = ref<AlgorithmIn>()
const getApiStandard = (version: string) => {
  // Temp, replace with commented code* once aanleverapi is live on production
  const standardVersion = 'v' + version.replace(/\./g, '_')
  const layout = getStandardConfig(standardVersion)
  apiStandard.value = layout?.AlgorithmIn.properties
}

getGrouping(data.value?.standard_version)
getApiStandard(data.value?.standard_version)

const parsedAlgoritme = computed(() => {
  // Any pre-processing to be done on the data itself, before display.
  if (!data.value) return {}
  return objectMap(data.value, (value: any) => {
    if (typeof value !== 'boolean') return value
    return value ? t(`yes`) : t(`no`)
  })
})

const structuredAlgoritme: ComputedRef<AlgorithmDisplay[]> = computed(() => {
  const helpTextVersion = textVersionMapping[data.value!.standard_version]

  // Uses the columnGrouping config to map the flat algoritme fields into groups.
  return columnGrouping.value.map((grouping) => {
    const key = grouping.key
    // Builds property list of a single group.
    const properties = grouping.rows
      .map((key) => {
        return {
          key,
          value: parsedAlgoritme.value[key as keyof Algoritme],
          keyDescription: t(
            `algorithmProperties.${helpTextVersion}.${key}.description`
          ),
          keyLabel: t(`algorithmProperties.${helpTextVersion}.${key}.label`),
        }
      })
      // Filters empty and not required fields. An empty string is considered empty.
      .filter((field) => {
        if (!apiStandard.value) return false
        const fieldConfig = apiStandard.value[field.key]
        return fieldConfig ? fieldConfig.show_always || !!field.value : false
      })
    return {
      key,
      keyLabel: t(`algorithmProperties.${helpTextVersion}.headers.${key}`),
      properties,
    }
  })
})
</script>
