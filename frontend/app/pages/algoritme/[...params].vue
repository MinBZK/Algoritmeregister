<template>
  <div>
    <div class="container row header-width">
      <div class="header-spacing">
        <DownloadDropdown
          :label="t('downloadThisAlgorithm')"
          :action="{
            currentPublished: algoritmeService.downloadOneUrl(
              algoritme?.lars || '',
              Language.NLD
            ),
            allPublished: algoritmeService.downloadAllPublishedVersionsOneUrl(
              algoritme?.lars || '',
              Language.NLD
            ),
          }"
        />
      </div>
    </div>
    <div class="container row container--centered">
      <div class="header-card">
        <h1>{{ algoritme!.name }}</h1>
        <GenericResultCard :algoritme="algoritme!"></GenericResultCard>
      </div>
      <AlgoritmeAccordionRows
        v-if="isMobile"
        :accordion-properties="structuredAlgoritme"
      />
      <AlgoritmeTabsTable
        v-if="!isMobile"
        :tabs-table-properties="structuredAlgoritme"
      />
      <AlgoritmeSimilarAlg :lars="lars" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { Language } from '@/types/algoritme'
import type { AlgorithmDisplay, Algoritme } from '~~/types/algoritme'
import type { AlgorithmIn } from '@/types/apiStandard'
import algoritmeService from '@/services/algoritme'
import { useMobileBreakpoint } from '~~/composables/useMobile'
import { objectMap } from '@/utils'
import type { TabsGrouping } from '@/types/layout'
import { textVersionMapping } from '~~/config/config'
import { algoritmePath } from '@/utils/canonical-path'
const route = useRoute()
const params = route.params.params || []

const { t } = useI18n()
const isMobile = useMobileBreakpoint().medium
const { getAndSetAlgoritme, algoritme } = useAlgoritme()

const lars = params.at(params.length - 2)!

if (!algoritme.value) {
  await getAndSetAlgoritme(lars)
}

if (!algoritme.value) {
  throw createError({
    statusCode: 404,
    fatal: true,
  })
}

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

  // // *replace with this commented code
  // await algoritmeService.getApiStandard(version).then((response) => {
  //   apiStandard.value =
  //     response.data.value.components.schemas.AlgorithmIn.properties
  // })
}

getGrouping(algoritme.value.standard_version)
getApiStandard(algoritme.value.standard_version)

const parsedAlgoritme = computed(() => {
  // Any pre-processing to be done on the data itself, before display.
  return objectMap(algoritme.value!, (value: any) => {
    if (typeof value !== 'boolean') return value
    return value ? t(`yes`) : t(`no`)
  })
})

const structuredAlgoritme: ComputedRef<AlgorithmDisplay[]> = computed(() => {
  const helpTextVersion = textVersionMapping[algoritme.value!.standard_version]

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

const length = 157
const truncatedDescription = computed(() => {
  const truncatedString = (
    algoritme.value?.description_short as string | null
  )?.substring(0, length)
  return truncatedString === algoritme.value?.description_short
    ? truncatedString
    : truncatedString + '...'
})

useSeoMeta({
  description: truncatedDescription.value,
  ogDescription: truncatedDescription.value,
})

// Built from the record rather than route.path: an algorithm is reachable at
// more than one URL, and the one we were served on may not be the canonical.
// undefined when the hierarchy was not resolved: no canonical is better than a
// guessed one pointing at a URL that redirects. The index signature on
// `Algoritme` means the field needs narrowing before use.
const canonicalUrl = computed(() => {
  const hierarchy = algoritme.value?.hierarchy_path
  if (typeof hierarchy !== 'string') return undefined
  return (
    `${useSiteConfig().url}/nl` +
    algoritmePath({
      lars: String(algoritme.value!.lars),
      org_id: String(algoritme.value!.org_id),
      name: String(algoritme.value!.name),
      hierarchy_path: hierarchy,
    })
  )
})

useHead({
  title: `${algoritme.value.name} - ${algoritme.value.organization}`,
  link: canonicalUrl.value
    ? [{ rel: 'canonical', href: canonicalUrl.value }]
    : [],
})
providePageTitle({
  title: `${algoritme.value.name} - ${algoritme.value.organization}`,
  labelType: 'plain-text',
})
</script>

<style lang="scss">
.header-width {
  max-width: 49em;
  width: 100%;
}

.header-spacing {
  width: inherit;
  display: flex;
  justify-content: flex-end;
  align-items: center;
}

@media (max-width: 40em) {
  .header-spacing {
    flex-direction: column !important;
    row-gap: 0.5em;
  }

  .header-width {
    width: auto;
  }
}

.header-card {
  border: 9px solid #e5f1f9;
  padding: 1em;
}

h1 {
  hyphens: auto;
}
</style>
