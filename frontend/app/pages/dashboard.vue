<template>
  <div v-if="loading">{{ t('dashboard.loadingText') }}</div>
  <div v-else-if="errorMessage">{{ errorMessage }}</div>
  <div v-else class="dashboard-page">
    <h1>{{ t('dashboard.title') }}</h1>
    <p class="margin-bottom-none font-28px">
      {{ dateStamp }}
    </p>
    <p>{{ t('dashboard.moreInfo') }}</p>
    <div aria-live="polite" class="sr-only">{{ tableToggleLiveMessage }}</div>
    <button
      class="button"
      :aria-expanded="isExpanded ? 'true' : 'false'"
      @click="toggleOverview()"
    >
      {{
        isExpanded
          ? t('dashboard.collapseOverview')
          : t('dashboard.expandOverview')
      }}
    </button>

    <dashboard-tab
      v-for="data in dashboardData.slice(0, 1)"
      :key="data.title"
      v-model="data.show"
      :title="data.title"
      :count="data.count"
      :count-unit="t('dashboard.trendLinesUnit')"
      :description="data.description"
      :icon="data.icon"
      @update:model-value="(value) => handleUpdate(value, data)"
    >
      <button
        class="button-table"
        :class="{ 'is-hidden': !data.show }"
        @click="toggleTableView(data)"
      >
        {{ displaybuttonName(data.showTable || false) }}
      </button>
      <br />
      <dashboard-period-selector
        v-if="data.show && data.trendSeries && data.range"
        :months="data.trendSeries[0]?.data.map((d) => d.date) ?? []"
        :model-value="data.range"
        @update:model-value="(value) => (data.range = value)"
      />
      <dashboard-table
        :class="{ 'is-hidden': !data.showTable }"
        :index="0"
        :series="filterTrend(data)"
      />
      <dashboard-trend-chart
        v-if="!data.showTable && data.trendSeries"
        :series="filterTrend(data)"
        :title="data.title"
        :x-axis-label="data.chartXAxisLabel || ''"
        :y-axis-label="data.chartYAxisLabel || ''"
      />
    </dashboard-tab>

    <dashboard-tab
      v-for="data in dashboardMiniTrendData"
      :key="data.title"
      v-model="data.show"
      :title="data.title"
      :count="data.count"
      :description="data.description"
      :icon="data.icon"
      @update:model-value="checkIfExpanded()"
    >
      <button
        class="button-table"
        :class="{ 'is-hidden': !data.show }"
        @click="toggleTableView(data)"
      >
        {{ displaybuttonName(data.showTable || false) }}
      </button>
      <br />
      <dashboard-period-selector
        v-if="data.show && data.miniSeries && data.range"
        :months="data.miniSeries[0]?.data.map((d) => d.date) ?? []"
        :model-value="data.range"
        @update:model-value="(value) => (data.range = value)"
      />
      <dashboard-table
        :class="{ 'is-hidden': !data.showTable }"
        :series="filterMini(data)"
      />
      <div v-if="!data.showTable" class="status-grid">
        <dashboard-trend-chart
          v-for="s in filterMini(data)"
          :key="s.name"
          :series="[s]"
          :title="s.name"
          :x-axis-label="data.chartXAxisLabel || ''"
          :y-axis-label="data.chartYAxisLabel || ''"
          :height="320"
        />
      </div>
    </dashboard-tab>

    <div class="item-title">{{ t('dashboard.onTheMap') }}</div>

    <dashboard-tab
      v-for="data in dashboardMapData"
      :id="`map-${data.organisationType}`"
      :key="data.title"
      v-model="data.show"
      :title="data.title"
      :count="data.count"
      :count-unit="t('dashboard.organisationsUnit')"
      :description="data.description"
      :click-on="data.clickOn"
      :icon="data.icon"
      @update:model-value="checkIfExpanded()"
    >
      <dashboard-base-map-svg
        v-if="data.show"
        :organisation-type="data.organisationType"
        :geojson-file="data.geojsonFile"
        :map-label="data.mapLabel"
        :initial-data="data.initialData"
        @number-of-organisations="data.count = $event"
      />
    </dashboard-tab>

    <div class="item-title">{{ t('dashboard.andFurther') }}</div>
    <dashboard-tab
      v-for="(data, index) in dashboardData.slice(1)"
      :key="data.title"
      v-model="data.show"
      :title="data.title"
      :count="data.count"
      :description="data.description"
      :legenda-description="data.legendaDescription"
      :icon="data.icon"
      @update:model-value="(value) => handleUpdate(value, data)"
    >
      <button
        class="button-table"
        :class="{ 'is-hidden': !(index === 0 && data.show) }"
        @click="toggleTableView(data)"
      >
        {{ displaybuttonName(data.showTable || false) }}
      </button>
      <br />
      <dashboard-table
        :class="{ 'is-hidden': !data.showTable }"
        :index="index + 2"
      />
      <dashboard-bar-chart
        v-if="!data.showTable && data.categoryData"
        :data="data.categoryData"
        :title="data.title"
        :x-axis-label="data.chartXAxisLabel || ''"
        :y-axis-label="data.chartYAxisLabel || ''"
      />
    </dashboard-tab>

    <dashboard-tab
      v-if="dashboardZboData"
      v-model="dashboardZboData.show"
      :title="dashboardZboData.title"
      :description="dashboardZboData.description"
      :icon="dashboardZboData.icon"
      @update:model-value="checkIfExpanded()"
    >
      <dashboard-zbo-treemap
        v-if="dashboardZboData.show"
        :data="dashboardZboData.data"
      />
    </dashboard-tab>
  </div>
</template>

<script setup lang="ts">
import { Language } from '@/types/algoritme'
import iconBarChart from '@/assets/images/icons/icon-bar-chart.svg'
import iconMap from '@/assets/images/icons/icon-maps.svg'
import iconChart from '@/assets/images/icons/timeline_24dp.svg'
import type { DocumentCount } from '@/services/aggregates'
import { countMapOrganisations } from '@/services/aggregates'
import dashboardService from '@/services/dashboard'
import { ACCENT_ORANGE, PRIMARY_BLUE } from '@/utils/dashboard-colors'
import { formatTodayDateStamp } from '@/utils/date-stamp'
import type {
  DashboardItem,
  DashboardMap,
  DashboardZbo,
  MiniTrendSeries,
  MonthlyCount,
  MonthRange,
  PublicationCategoriesCount,
  TrendSeries,
  ZboCount,
} from '@/types/dashboard'
import type { MiniTrendCategory } from '@/utils/mini-trend-categories'
import {
  PUBCAT_CATEGORIES,
  STATUS_CATEGORIES,
} from '@/utils/mini-trend-categories'

const { t, locale } = useI18n()
const { p } = useTextLoader()
// Captured synchronously so service calls made after an `await` (which lose the
// Nuxt instance context during SSR) can be re-run inside a valid context.
const nuxtApp = useNuxtApp()
const loading = ref<boolean>(false)
const isExpanded = ref<boolean>(true)
const errorMessage = ref<string>()

// The date the dashboard is current as of — computed live on the client (real
// time), so it always reflects the actual current date. Rendered inside
// <client-only> to keep the computation off the server and avoid a hydration
// mismatch.
const dateStamp = computed(() => formatTodayDateStamp(t, locale.value))
const dashboardData = ref<DashboardItem[]>([])
const dashboardMapData = ref<DashboardMap[]>([])
const dashboardZboData = ref<DashboardZbo | null>(null)
// Standalone mini-trend panels (status + publication category): each shows three
// small line charts sharing one period window under its own dropdown. Kept out of
// `dashboardData` (whose slice logic drives the other panels).
const dashboardMiniTrendData = ref<DashboardItem[]>([])

// Build the (localized, coloured, ordered) chart lines for a mini-trend panel
// from its central category config and the normalized series from the backend.
// Order/label/colour all come from the config — no values are hardcoded here.
const buildSeriesFromConfig = (
  categories: readonly MiniTrendCategory[],
  raw: MiniTrendSeries[]
): TrendSeries[] => {
  const byValue = new Map(raw.map((s) => [s.value, s.data]))
  return categories
    .filter((c) => byValue.has(c.value))
    .map((c) => ({
      name: t(c.labelKey),
      data: byValue.get(c.value) ?? [],
      color: c.color,
    }))
}

const fetchMapDataset = async (
  organisationType: string
): Promise<DocumentCount[]> => {
  try {
    if (organisationType === 'municipality') {
      return await dashboardService.getMunicipalityData()
    }
    if (organisationType === 'province') {
      return await dashboardService.getProvinceData()
    }
    if (organisationType === 'waterAuthority') {
      return await dashboardService.getWaterAuthorityData()
    }
    if (organisationType === 'environmentalService') {
      return await dashboardService.getEnvironmentalServiceData()
    }
    if (organisationType === 'safetyRegion') {
      return await dashboardService.getSafetyData()
    }
    if (organisationType === 'ggdRegion') {
      return await dashboardService.getGGDRegionData()
    }
    if (organisationType === 'taxCollaboration') {
      return await dashboardService.getTaxCollaborationData()
    }
    if (organisationType === 'jeugdzorgregio') {
      return await dashboardService.getJeugdzorgRegioData()
    }
  } catch (error) {
    console.error(
      '[dashboard] Failed to prefetch map data',
      organisationType,
      error
    )
  }
  return []
}

const isDashboardItem = (data: any): data is DashboardItem => {
  return (data as DashboardItem).showTable !== undefined
}

// Slice every trend series down to the item's selected period window
// (inclusive "m-yyyy" bounds). All series share the same monthly axis, so the
// first series determines the slice bounds. Both the chart and the data table
// render the result.
const sliceToRange = (
  series: TrendSeries[],
  range?: MonthRange
): TrendSeries[] => {
  if (!range || series.length === 0) return series
  const dates = series[0]!.data.map((d) => d.date)
  const fromIdx = dates.indexOf(range.from)
  const toIdx = dates.indexOf(range.to)
  if (fromIdx === -1 || toIdx === -1) return series
  return series.map((s) => ({ ...s, data: s.data.slice(fromIdx, toIdx + 1) }))
}

// Trend lines can start in different months — e.g. "publicerende organisaties"
// only exists from the first publication onward, while "aangesloten organisaties"
// starts earlier. filterTrend and the chart align series positionally on one
// shared axis, so first bring every line onto the same month axis: the longest
// series spans the full range, and any month a shorter cumulative line is missing
// predates its first value and therefore counts as 0.
const alignTrendSeries = (seriesList: TrendSeries[]): TrendSeries[] => {
  if (seriesList.length === 0) return seriesList
  const axis = seriesList.reduce((a, b) =>
    b.data.length > a.data.length ? b : a
  ).data
  return seriesList.map((s) => {
    const byDate = new Map(s.data.map((d) => [d.date, d.count]))
    return {
      ...s,
      data: axis.map((d) => ({ date: d.date, count: byDate.get(d.date) ?? 0 })),
    }
  })
}

const filterTrend = (item: DashboardItem): TrendSeries[] =>
  sliceToRange(item.trendSeries ?? [], item.range)

// A mini-trend panel's three lines share the same monthly axis, so a single
// slice keeps them aligned; each sliced series is rendered as its own mini chart.
const filterMini = (item: DashboardItem): TrendSeries[] =>
  sliceToRange(item.miniSeries ?? [], item.range)

// An item offers a chart view if it has either a static graph (HTML) or
// interactive trend data; table-only items (e.g. national organisations) do not.
const hasChartView = (item: DashboardItem): boolean =>
  'trendSeries' in item || 'categoryData' in item

const checkIfExpanded = () => {
  let atLeastOne = false
  for (const item in dashboardData.value) {
    const dataItem = dashboardData.value[item]
    if (dataItem?.show) {
      atLeastOne = true
    }
  }
  for (const item in dashboardMapData.value) {
    const mapDataItem = dashboardMapData.value[item]
    if (mapDataItem?.show) {
      atLeastOne = true
    }
  }
  if (dashboardZboData.value?.show) {
    atLeastOne = true
  }
  if (dashboardMiniTrendData.value.some((item) => item.show)) {
    atLeastOne = true
  }
  if (atLeastOne) {
    isExpanded.value = true
  } else {
    isExpanded.value = false
  }
}

const handleUpdate = (value: boolean, data: DashboardItem) => {
  if (!data.show && isDashboardItem(data)) {
    if (!hasChartView(data)) {
      data.showTable = true
    } else {
      data.showTable = value
    }
  }
  checkIfExpanded()
}

const displaybuttonName = (showTable: boolean) => {
  if (showTable) {
    return t('dashboard.showGraph')
  } else {
    return t('dashboard.showDatatable')
  }
}

const tableToggleLiveMessage = ref('')

const toggleTableView = (data: DashboardItem) => {
  data.showTable = !data.showTable
  tableToggleLiveMessage.value = data.showTable
    ? t('dashboard.datatableShown')
    : t('dashboard.graphShown')
}

const toggleOverview = () => {
  for (const item in dashboardData.value) {
    const dataItem = dashboardData.value[item]
    if (dataItem) {
      dataItem.show = !isExpanded.value
      if (!hasChartView(dataItem)) {
        dataItem.showTable = true
      } else {
        dataItem.showTable = false
      }
    }
  }
  for (const item in dashboardMapData.value) {
    const mapDataItem = dashboardMapData.value[item]
    if (mapDataItem) {
      mapDataItem.show = !isExpanded.value
    }
  }
  if (dashboardZboData.value) {
    dashboardZboData.value.show = !isExpanded.value
  }
  for (const item of dashboardMiniTrendData.value) {
    item.show = !isExpanded.value
    // Mini-trend panels always have their charts; default to the graph view.
    item.showTable = false
  }
  isExpanded.value = !isExpanded.value
}

interface DashboardItemConfig {
  title: string
  description: string
  icon: string
  trendKey?: string
  categoryKey?: string
  chartXAxisLabel?: string
  chartYAxisLabel?: string
  legendaDescription?: string
}

const dashboardDataToAdd: DashboardItemConfig[] = [
  {
    // Combined chart: connected organisations + published algorithm
    // descriptions as two selectable lines sharing one "Aantal" axis.
    title: t('dashboard.trendLines'),
    description: t('dashboard.organisationsTrendDescription'),
    trendKey: 'organisations',
    chartXAxisLabel: t('dashboard.periodInMonths'),
    chartYAxisLabel: t('dashboard.countAxis'),
    icon: iconChart,
  },
  {
    title: t('dashboard.publicationCategories'),
    description: t('dashboard.publicationCategoriesDescription'),
    categoryKey: 'categories',
    chartXAxisLabel: t('dashboard.publicationCategories'),
    chartYAxisLabel: t('dashboard.numberOfAlgorithmDescriptions'),
    icon: iconBarChart,
  },
  {
    title: t('dashboard.publicationCategoriesPerMinistry'),
    description: t('dashboard.publicationCategoriesPerMinistryDescription'),
    icon: iconBarChart,
  },
  {
    title: t('dashboard.nationalOrganisations'),
    description: t('dashboard.nationalOrganisationsDescription'),
    legendaDescription: t('dashboard.natOrgLegendaDescription'),
    icon: iconBarChart,
  },
]

const dashboardMapDataToAdd = [
  {
    organisationType: 'municipality',
    title: t('dashboard.municipalities'),
    description: t('dashboard.municipalityMapDescription'),
    clickOn: t('dashboard.clickOnMunicipality'),
    mapLabel: t('dashboard.municipalityMapLabel'),
    geojsonFile: 'gemeentegrenzen.json',
  },
  {
    organisationType: 'province',
    title: t('dashboard.provinces'),
    description: t('dashboard.provinceMapDescription'),
    clickOn: t('dashboard.clickOnProvince'),
    mapLabel: t('dashboard.provinceMapLabel'),
    geojsonFile: 'provinciegrenzen.json',
  },
  {
    organisationType: 'waterAuthority',
    title: t('dashboard.waterAuthorities'),
    description: t('dashboard.waterAuthoritiesMapDescription'),
    clickOn: t('dashboard.clickOnWaterAuthority'),
    mapLabel: t('dashboard.waterAuthorityMapLabel'),
    geojsonFile: 'waterschapsgrenzen.json',
  },
  {
    organisationType: 'environmentalService',
    title: t('dashboard.environmentalServices'),
    description: t('dashboard.environmentalServicesMapDescription'),
    clickOn: t('dashboard.clickOnEnvironmentalService'),
    mapLabel: t('dashboard.environmentalServiceMapLabel'),
    geojsonFile: 'omgevingsdienstgrenzen.json',
  },
  {
    organisationType: 'safetyRegion',
    title: t('dashboard.safetyRegions'),
    description: t('dashboard.safetyRegionsMapDescription'),
    clickOn: t('dashboard.clickOnSafetyRegion'),
    mapLabel: t('dashboard.safetyRegionMapLabel'),
    geojsonFile: 'veiligheidsregiosgrenzen.json',
  },
  {
    organisationType: 'ggdRegion',
    title: t('dashboard.ggdRegions'),
    description: t('dashboard.ggdRegionMapDescription'),
    clickOn: t('dashboard.clickOnGGDRegion'),
    mapLabel: t('dashboard.ggdRegionMapLabel'),
    geojsonFile: 'GGD-regios.json',
  },
  {
    organisationType: 'taxCollaboration',
    title: t('dashboard.taxCollaborations'),
    description: t('dashboard.taxCollaborationsMapDescription'),
    clickOn: t('dashboard.clickOnTaxCollaboration'),
    mapLabel: t('dashboard.taxCollaborationMapLabel'),
    geojsonFile: 'gemeentegrenzen.json',
  },
  {
    organisationType: 'jeugdzorgregio',
    title: t('dashboard.jeugdzorgRegios'),
    description: t('dashboard.jeugdzorgRegiosMapDescription'),
    clickOn: t('dashboard.clickOnJeugdzorgRegio'),
    mapLabel: t('dashboard.jeugdzorgRegioMapLabel'),
    geojsonFile: 'gemeentegrenzen.json',
  },
]

// Fetch all dashboard data in a single useAsyncData call so the SSR payload is
// transferred to the client. Without this the maps re-fetch on hydration with
// $fetch and can disagree with the server render, causing hydration mismatches.
// Keeping server and client identical lets BaseMapSvg render its server-side
// table fallback (used for archiving) without needing <client-only>.
const { data: dashboardRaw, error: dashboardError } = await useAsyncData(
  // Key on the locale so a language switch refetches with the per-language
  // category values and labels.
  () => `dashboard-${locale.value}`,
  async () => {
    const mapDatasetEntries = await Promise.all(
      dashboardMapDataToAdd.map(
        async (item) =>
          [
            item.organisationType,
            await nuxtApp.runWithContext(() =>
              fetchMapDataset(item.organisationType)
            ),
          ] as const
      )
    )
    const mapDatasets: Record<string, DocumentCount[]> =
      Object.fromEntries(mapDatasetEntries)

    let zboData: ZboCount[] | null = null
    try {
      zboData = await nuxtApp.runWithContext(() =>
        dashboardService.getZboData()
      )
    } catch (error) {
      console.error('[dashboard] Failed to load ZBO data', error)
    }

    let joinedPerMonth: MonthlyCount[] = []
    let publishedPerMonth: MonthlyCount[] = []
    let publishingPerMonth: MonthlyCount[] = []
    let publicationCategories: PublicationCategoriesCount[] = []
    let statusTrend: MiniTrendSeries[] = []
    let pubcatTrend: MiniTrendSeries[] = []
    const lang = Language.NLD
    try {
      ;[
        joinedPerMonth,
        publishedPerMonth,
        publishingPerMonth,
        publicationCategories,
        statusTrend,
        pubcatTrend,
      ] = await Promise.all([
        nuxtApp.runWithContext(() => dashboardService.getJoinedOrgData()),
        nuxtApp.runWithContext(() => dashboardService.getPublishedAlgData()),
        nuxtApp.runWithContext(() => dashboardService.getPublishingOrgData()),
        nuxtApp.runWithContext(() =>
          dashboardService.getPubCategoriesData(lang)
        ),
        nuxtApp.runWithContext(() => dashboardService.getStatusTrendData(lang)),
        nuxtApp.runWithContext(() => dashboardService.getPubcatTrendData(lang)),
      ])
    } catch (error) {
      console.error('[dashboard] Failed to load chart data', error)
    }

    return {
      mapDatasets,
      zboData,
      joinedPerMonth,
      publishedPerMonth,
      publishingPerMonth,
      publicationCategories,
      statusTrend,
      pubcatTrend,
    }
  }
)

if (dashboardError.value) {
  errorMessage.value = dashboardError.value.message
} else if (dashboardRaw.value) {
  const {
    mapDatasets,
    zboData,
    joinedPerMonth,
    publishedPerMonth,
    publishingPerMonth,
    publicationCategories,
    statusTrend,
    pubcatTrend,
  } = dashboardRaw.value

  // Three lines on one "Aantal" axis. Line 1 keeps the brand blue (applied in
  // DashboardTrendChart); lines 2 and 3 get explicit house colours.
  const trendSeriesByKey: Record<string, TrendSeries[]> = {
    organisations: alignTrendSeries([
      {
        name: t('dashboard.joinedOrganisationsAxis'),
        data: joinedPerMonth ?? [],
      },
      {
        name: t('dashboard.publishedAlgorithmsAxis'),
        data: publishedPerMonth ?? [],
        color: PRIMARY_BLUE,
      },
      {
        name: t('dashboard.publishingOrganisationsAxis'),
        data: publishingPerMonth ?? [],
        color: ACCENT_ORANGE,
      },
    ]),
  }

  for (const cfg of dashboardDataToAdd) {
    const item: DashboardItem = {
      show: true,
      title: cfg.title,
      description: cfg.description,
      showTable: true,
      icon: cfg.icon,
    }
    if (cfg.trendKey) {
      const series = trendSeriesByKey[cfg.trendKey] ?? []
      item.trendSeries = series
      item.chartXAxisLabel = cfg.chartXAxisLabel
      item.chartYAxisLabel = cfg.chartYAxisLabel
      // The first series (connected organisations) drives the shared month axis.
      const primary = series[0]?.data ?? []
      if (primary.length) {
        // Header badge shows the number of trend lines, not a single line's
        // value — a multi-line panel has no meaningful single headline total.
        item.count = series.length
        // Default window: the last 12 months (or everything if shorter).
        const fromIdx = Math.max(0, primary.length - 12)
        item.range = {
          from: primary[fromIdx]!.date,
          to: primary[primary.length - 1]!.date,
        }
      }
    }
    if (cfg.categoryKey) {
      item.categoryData = publicationCategories ?? []
      item.chartXAxisLabel = cfg.chartXAxisLabel
      item.chartYAxisLabel = cfg.chartYAxisLabel
    }
    if (cfg.legendaDescription) {
      item.legendaDescription = cfg.legendaDescription
    }
    dashboardData.value.push(item)
  }

  // Build a standalone mini-trend panel (status or publication category): one
  // mini-chart line per value, ordered for display, sharing a single period
  // window. Returns null when there is no data to show.
  const buildMiniTrendItem = (
    series: TrendSeries[],
    title: string,
    description: string
  ): DashboardItem | null => {
    if (!series.length) return null
    const item: DashboardItem = {
      show: true,
      title,
      description,
      showTable: false,
      icon: iconChart,
      miniSeries: series,
      chartXAxisLabel: t('dashboard.periodInMonths'),
      chartYAxisLabel: t('dashboard.countAxis'),
    }
    // All series share the same monthly axis (first series drives it).
    const axis = series[0]?.data ?? []
    if (axis.length) {
      // Header total: the latest month summed across all lines (published total).
      item.count = series.reduce(
        (sum, s) => sum + (s.data[s.data.length - 1]?.count ?? 0),
        0
      )
      // Default window: the last 12 months (or everything if shorter).
      const fromIdx = Math.max(0, axis.length - 12)
      item.range = {
        from: axis[fromIdx]!.date,
        to: axis[axis.length - 1]!.date,
      }
    }
    return item
  }

  const statusSeries = buildSeriesFromConfig(
    STATUS_CATEGORIES,
    statusTrend ?? []
  )
  const pubcatSeries = buildSeriesFromConfig(
    PUBCAT_CATEGORIES,
    pubcatTrend ?? []
  )

  const miniTrendItems = [
    buildMiniTrendItem(
      statusSeries,
      t('dashboard.statusTrendTitle'),
      t('dashboard.statusTrendDescription')
    ),
    buildMiniTrendItem(
      pubcatSeries,
      t('dashboard.pubcatTrendTitle'),
      t('dashboard.pubcatTrendDescription')
    ),
  ].filter((item): item is DashboardItem => item !== null)
  dashboardMiniTrendData.value.push(...miniTrendItems)

  const mapItems = dashboardMapDataToAdd.map((item) => {
    const initialData = mapDatasets[item.organisationType] ?? []
    return {
      show: true,
      organisationType: item.organisationType,
      title: item.title,
      count: countMapOrganisations(item.organisationType, initialData),
      description: item.description,
      clickOn: item.clickOn,
      mapLabel: item.mapLabel,
      icon: iconMap,
      geojsonFile: item.geojsonFile,
      initialData,
    } satisfies DashboardMap
  })
  dashboardMapData.value.push(...mapItems)

  if (zboData) {
    dashboardZboData.value = {
      show: true,
      title: t('dashboard.zboOrganisations'),
      description: t('dashboard.zboOrganisationsDescription'),
      icon: iconBarChart,
      data: zboData,
    }
  }
}

const route = useRoute()

const openDashboardMapFromHash = async (hash: string): Promise<boolean> => {
  if (hash?.startsWith('#map-')) {
    const typeFromHash = hash.replace('#map-', '')
    const target = dashboardMapData.value.find(
      (d) => d.organisationType === typeFromHash
    )
    if (target) {
      target.show = true
      isExpanded.value = true
      await nextTick()
      document
        .getElementById(hash.slice(1))
        ?.scrollIntoView({ behavior: 'smooth' })
      return true
    }
  }
  return false
}

onMounted(async () => {
  toggleOverview()
  await openDashboardMapFromHash(route.hash)
})

watch(
  () => route.hash,
  async (hash) => {
    await openDashboardMapFromHash(hash)
  }
)
useHead({ title: () => p('Dashboard.title-tag') })
providePageTitle({
  title: 'Dashboard.title-tag',
  labelType: 'text-loader-index',
})
</script>

<style scoped lang="scss">
.dashboard-page {
  margin-bottom: 2em;
}

.margin-bottom-none {
  margin-bottom: 0;
}

.font-28px {
  font-size: 28px;
}

.item-title {
  font-weight: bold;
  margin-top: 20px;
}

// Three publication-status mini charts side by side; stack on narrow screens.
.status-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-top: 10px;
}

@media (max-width: 1000px) {
  .status-grid {
    grid-template-columns: 1fr;
  }
}

:deep(.button-table),
.button-overview {
  all: unset;
  cursor: pointer;
  border-radius: 4px;
  height: 38px;
  padding: 1px 10px;
  font-size: 14px;
  align-content: center;
  text-align: center;
  box-shadow: none !important;
}

:deep(.button-table) {
  color: white;
  float: right;
  background-color: #154273;
  position: relative;
  z-index: 1;
}

:deep(.button-table):active {
  background-color: #e5f1f9;
  color: #000;
  outline: 2px solid #000;
}

:deep(.button-table):hover {
  background-color: #10345c;
  color: #fff;
}

:deep(.button-table):focus-visible,
.button-overview:focus-visible {
  outline: 2px solid #000;
}

@media (min-width: 1100px) {
  :deep(.base-map-button) {
    width: 33.5%;
    float: left;
  }
}

.button-overview {
  border: 1px solid #154273;
  font-weight: bold;
  color: #154273;
  margin: 10px 0;
}

@media (max-width: 768px) {
  .button {
    width: 100%;
    box-sizing: inherit;
  }
}
</style>
