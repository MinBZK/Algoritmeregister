<template>
  <div>
    <div class="row">
      <table v-if="isTrendTable" class="trend-table">
        <thead>
          <tr>
            <th scope="col">
              <span>{{ t('dashboard.month') }}</span>
            </th>
            <th v-for="s in series" :key="s.name" scope="col">
              {{ s.name }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in trendRows" :key="row.date">
            <td class="word-break">{{ row.date }}</td>
            <td v-for="(value, i) in row.values" :key="i">
              <b>{{ value }}</b>
            </td>
          </tr>
        </tbody>
      </table>
      <!-- Stacks into cards on phones; the roles keep the table semantics that
           changing `display` would otherwise drop. -->
      <table v-else-if="useTableDataNatOrg" class="stacked-table" role="table">
        <thead>
          <tr role="row">
            <th scope="col" role="columnheader">
              <span>{{ columnName }}</span>
            </th>
            <th scope="col" role="columnheader">
              {{ columnName2 }}
            </th>
            <th scope="col" role="columnheader">
              {{ columnName3 }}
            </th>
            <th scope="col" role="columnheader">
              {{ columnName4 }}
            </th>
            <th scope="col" role="columnheader">
              {{ columnName5 }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in tableDataNatOrg" :key="row.name" role="row">
            <td class="word-break" :data-label="columnName">
              <NuxtLink
                v-if="row.org_id"
                :to="localePath('organisatie') + '/' + row.org_id"
                :aria-label="
                  unescapeI18nParam(
                    t('dashboard.goToOrgPage', { name: row.display_name })
                  )
                "
              >
                {{ row.display_name }}
              </NuxtLink>
              <span v-else>{{ row.display_name }}</span>
            </td>
            <td :data-label="columnName2">
              <NuxtLink
                v-if="row.Total > 0"
                :to="
                  localePath('algoritme') +
                  '?ministry=' +
                  encodeURIComponent(row.name)
                "
                :aria-label="
                  unescapeI18nParam(
                    t(
                      'dashboard.viewAlgorithmsForOrg',
                      { count: row.Total, name: row.display_name },
                      row.Total
                    )
                  )
                "
              >
                <b>{{ row.Total }}</b>
              </NuxtLink>
              <b v-else>{{ row.Total }}</b>
            </td>
            <td :data-label="columnName3">
              <NuxtLink
                v-if="row.KD > 0 && row.org_id"
                :to="
                  localePath('algoritme') +
                  '?organisation=' +
                  encodeURIComponent(row.org_id)
                "
                :aria-label="
                  unescapeI18nParam(
                    t(
                      'dashboard.viewMinistryAlgorithmsForOrg',
                      { count: row.KD, name: row.display_name },
                      row.KD
                    )
                  )
                "
              >
                <b>{{ row.KD }}</b>
              </NuxtLink>
              <b v-else>{{ row.KD }}</b>
            </td>
            <td :data-label="columnName4">
              <NuxtLink
                v-if="row.Agentschap > 0"
                :to="
                  localePath('algoritme') +
                  '?ministry=' +
                  encodeURIComponent(row.name) +
                  '&organisationtype=agentschap'
                "
                :aria-label="
                  unescapeI18nParam(
                    t(
                      'dashboard.viewAgentschapAlgorithmsForOrg',
                      { count: row.Agentschap, name: row.display_name },
                      row.Agentschap
                    )
                  )
                "
              >
                <b>{{ row.Agentschap }}</b>
              </NuxtLink>
              <b v-else>{{ row.Agentschap }}</b>
            </td>
            <td :data-label="columnName5">
              <NuxtLink
                v-if="row.Overig > 0"
                :to="
                  localePath('algoritme') +
                  '?ministry=' +
                  encodeURIComponent(row.name) +
                  '&organisationtype=nationaal_overig'
                "
                :aria-label="
                  unescapeI18nParam(
                    t(
                      'dashboard.viewOverigAlgorithmsForOrg',
                      { count: row.Overig, name: row.display_name },
                      row.Overig
                    )
                  )
                "
              >
                <b>{{ row.Overig }}</b>
              </NuxtLink>
              <b v-else>{{ row.Overig }}</b>
            </td>
          </tr>
        </tbody>
      </table>
      <table
        v-else-if="useTableDataPubcatMinistry"
        class="stacked-table"
        role="table"
      >
        <thead>
          <tr role="row">
            <th scope="col" role="columnheader">
              <span>{{ columnName }}</span>
            </th>
            <th scope="col" role="columnheader">
              {{ columnName2 }}
            </th>
            <th scope="col" role="columnheader">
              {{ columnName3 }}
            </th>
            <th scope="col" role="columnheader">
              {{ columnName4 }}
            </th>
            <th scope="col" role="columnheader">
              {{ columnName5 }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in tableDataPubcatMinistry" :key="row.name" role="row">
            <td class="word-break" :data-label="columnName">
              <NuxtLink
                v-if="row.org_id"
                :to="localePath('organisatie') + '/' + row.org_id"
                :aria-label="
                  unescapeI18nParam(
                    t('dashboard.goToOrgPage', { name: row.display_name })
                  )
                "
              >
                {{ row.display_name }}
              </NuxtLink>
              <span v-else>{{ row.display_name }}</span>
            </td>
            <td :data-label="columnName2">
              <NuxtLink
                v-if="row.total > 0"
                :to="
                  localePath('algoritme') +
                  '?ministry=' +
                  encodeURIComponent(row.name)
                "
                :aria-label="
                  unescapeI18nParam(
                    t(
                      'dashboard.viewAlgorithmsForOrg',
                      { count: row.total, name: row.display_name },
                      row.total
                    )
                  )
                "
              >
                <b>{{ row.total }}</b>
              </NuxtLink>
              <b v-else>{{ row.total }}</b>
            </td>
            <td :data-label="columnName3">
              <NuxtLink
                v-if="row.high_risk > 0"
                :to="createMinistryCategoryLink(row.name, row.high_risk_value)"
                :aria-label="
                  unescapeI18nParam(
                    t(
                      'dashboard.viewMinistryCategoryAlgorithms',
                      {
                        count: row.high_risk,
                        name: row.display_name,
                        category: columnName3,
                      },
                      row.high_risk
                    )
                  )
                "
              >
                <b>{{ row.high_risk }}</b>
              </NuxtLink>
              <b v-else>{{ row.high_risk }}</b>
            </td>
            <td :data-label="columnName4">
              <NuxtLink
                v-if="row.impactful > 0"
                :to="createMinistryCategoryLink(row.name, row.impactful_value)"
                :aria-label="
                  unescapeI18nParam(
                    t(
                      'dashboard.viewMinistryCategoryAlgorithms',
                      {
                        count: row.impactful,
                        name: row.display_name,
                        category: columnName4,
                      },
                      row.impactful
                    )
                  )
                "
              >
                <b>{{ row.impactful }}</b>
              </NuxtLink>
              <b v-else>{{ row.impactful }}</b>
            </td>
            <td :data-label="columnName5">
              <NuxtLink
                v-if="row.other > 0"
                :to="createMinistryCategoryLink(row.name, row.other_value)"
                :aria-label="
                  unescapeI18nParam(
                    t(
                      'dashboard.viewMinistryCategoryAlgorithms',
                      {
                        count: row.other,
                        name: row.display_name,
                        category: columnName5,
                      },
                      row.other
                    )
                  )
                "
              >
                <b>{{ row.other }}</b>
              </NuxtLink>
              <b v-else>{{ row.other }}</b>
            </td>
          </tr>
        </tbody>
      </table>
      <table v-else class="dashboard-table">
        <thead>
          <tr>
            <th scope="col">
              <span>{{ columnName }}</span>
            </th>
            <th scope="col">
              {{ columnName2 }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in tableData" :key="displayNameOrCategory(row)">
            <td class="word-break">
              <span v-if="'category' in row && row.count > 0">
                <NuxtLink
                  :to="createAlgoritmeLinkPublicationcategory(row.category)"
                  :aria-label="
                    unescapeI18nParam(
                      t(
                        'dashboard.viewAlgorithmsForCategory',
                        { count: row.count, category: row.category },
                        row.count
                      )
                    )
                  "
                >
                  {{ displayNameOrCategory(row) }}
                </NuxtLink>
              </span>
              <span v-else>{{ displayNameOrCategory(row) }}</span>
            </td>
            <td>
              <b>
                {{ row.count }}
              </b>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Language } from '@/types/algoritme'
import dashboardService from '@/services/dashboard'
import type {
  OrganisationTop20,
  PublicationCategoriesCount,
  MonthlyCount,
  NationalOrganisationsCountDashboard,
  PublicationCategoryPerMinistryDashboard,
  TrendSeries,
} from '@/types/dashboard'
import { unescapeI18nParam } from '@/utils/unescape-i18n-param'

const props = withDefaults(
  defineProps<{
    index?: number
    // When provided (the combined trend item, index 0), render these
    // already-fetched and period-filtered lines as one column per series
    // instead of fetching; the parent owns the header total.
    series?: TrendSeries[]
  }>(),
  {
    index: 0,
    series: undefined,
    title: '',
  }
)
const { t } = useI18n()
const localePath = useLocalePath()
const tableData = ref<
  (MonthlyCount | PublicationCategoriesCount | OrganisationTop20)[]
>([])

// The trend item passes its (period-filtered) series; render a month column
// plus one value column per line. All series share the same monthly axis, so
// the first series drives the rows.
const isTrendTable = computed(() => (props.series?.length ?? 0) > 0)
const trendRows = computed(() => {
  const series = props.series ?? []
  const base = series[0]?.data ?? []
  return base.map((d, i) => ({
    date: d.date,
    values: series.map((s) => s.data[i]?.count ?? 0),
  }))
})
const tableDataNatOrg = ref<NationalOrganisationsCountDashboard[]>([])
const tableDataPubcatMinistry = ref<PublicationCategoryPerMinistryDashboard[]>(
  []
)
const columnName = ref('' as string)
const columnName2 = ref('' as string)
const columnName3 = ref('' as string)
const columnName4 = ref('' as string)
const columnName5 = ref('' as string)

const useTableDataNatOrg = computed(() => {
  return tableDataNatOrg.value.length > 0
})

const useTableDataPubcatMinistry = computed(() => {
  return tableDataPubcatMinistry.value.length > 0
})

const fetchData = async () => {
  // The combined trend item (index 0) is rendered from `series` via
  // `trendRows`; nothing to fetch here.
  if (isTrendTable.value) {
    return
  }
  if (props.index === 2) {
    const { data } = await dashboardService.getPubCategories(Language.NLD)
    columnName.value = t('dashboard.publicationCategories')
    columnName2.value = t('dashboard.numberOfMatches')
    tableData.value = data.value ?? []
  }
  if (props.index === 3) {
    const { data } = await dashboardService.getPublicationCategoriesPerMinistry(
      Language.NLD
    )
    columnName.value = t('dashboard.organisation')
    columnName2.value = t('dashboard.ministeryTotal')
    columnName3.value = t('dashboard.pubcatHighRisk')
    columnName4.value = t('dashboard.pubcatImpactful')
    columnName5.value = t('dashboard.pubcatOther')
    tableDataPubcatMinistry.value = data.value ?? []
  }
  if (props.index === 4) {
    const { data } = await dashboardService.getNationalOrgs(Language.NLD)
    columnName.value = t('dashboard.organisation')
    columnName2.value = t('dashboard.ministeryTotal')
    columnName3.value = t('dashboard.KD')
    columnName4.value = t('dashboard.AG')
    columnName5.value = t('dashboard.other')
    tableDataNatOrg.value = data.value ?? []
  }
}

function displayNameOrCategory(
  row: MonthlyCount | OrganisationTop20 | PublicationCategoriesCount
): string {
  if ('name' in row) {
    return row.name
  }
  if ('date' in row) {
    return row.date
  }
  if ('category' in row) {
    return row.category
  }
  return ''
}

function createAlgoritmeLinkPublicationcategory(name: string): string {
  return (
    localePath('algoritme') + '?publicationcategory=' + encodeURIComponent(name)
  )
}

// Links a ministry × publication-category cell to the pre-filtered algorithm overview.
// `category` must be the exact per-language stored publication_category value returned by
// the API, so the overview filter matches (identical to the ?publicationcategory= contract).
function createMinistryCategoryLink(name: string, category: string): string {
  return (
    localePath('algoritme') +
    '?ministry=' +
    encodeURIComponent(name) +
    '&publicationcategory=' +
    encodeURIComponent(category)
  )
}

await fetchData()
</script>

<style scoped lang="scss">
@use '/assets/styles/colors' as colors;

.word-break {
  word-break: break-word;
}

.dashboard-table {
  margin-top: 30px;
  min-width: auto;
  width: 30%;

  td,
  th {
    padding: 10px;
  }

  th:nth-child(2),
  td:nth-child(2) {
    width: 80px;
    text-align: right;
  }
}

// The combined trend table has three columns (month + one value column per
// line) with long headers, so it needs its own sizing: the 2-column
// .dashboard-table clamps column 2 to 80px, which makes the long headers
// overlap. Give the value columns room and let the headers wrap.
.trend-table {
  margin-top: 30px;

  td,
  th {
    padding: 10px;
    vertical-align: top;
  }

  th {
    text-align: left;
  }

  th:not(:first-child),
  td:not(:first-child) {
    min-width: 150px;
    text-align: right;
    white-space: normal;
  }
}

@media (max-width: 1100px) {
  .dashboard-table,
  .trend-table {
    width: 100%;
  }
}

@media (max-width: 1000px) {
  .dashboard-map-table {
    min-width: 100% !important;

    td:first-child,
    th:first-child {
      width: 50% !important;
    }
  }
}

.row {
  overflow-x: auto;
  margin-bottom: 0em;
  td,
  th {
    padding: 10px;
  }
  td:nth-child(n + 2) {
    text-align: right;
  }
}

table {
  min-width: 600px;
  border-collapse: collapse;
  margin-bottom: 0em;
}

@media (max-width: 1000px) {
  .row {
    display: block;
    width: 100%;
  }
}

@media (max-width: 768px) {
  table {
    min-width: 0;
  }

  th,
  td {
    overflow-wrap: anywhere;
  }

  td:nth-child(n + 2) {
    overflow-wrap: normal;
    white-space: nowrap;
  }

  .trend-table {
    th:not(:first-child),
    td:not(:first-child) {
      min-width: 0;
    }
  }

  // Stacks into one card per organisation. The <thead> is visually hidden, not
  // display:none, so screen readers keep the column headers.
  .stacked-table {
    min-width: 0;
    display: block;

    thead {
      position: absolute;
      width: 1px;
      height: 1px;
      overflow: hidden;
      clip: rect(0 0 0 0);
      clip-path: inset(50%);
      white-space: nowrap;
    }

    tbody,
    tr,
    td {
      display: block;
      width: 100%;
      box-sizing: border-box;
    }

    $indent: 0.5em;

    tr {
      margin-bottom: 12px;
      padding: 0 10px;
      border: 1px solid colors.$tooltip-border;
      border-radius: 4px;
      overflow: hidden;
    }

    td,
    td:nth-child(n + 2) {
      padding: 1px 0;
      border: none;
      font-size: 0.85em;
      text-align: left;
      overflow-wrap: break-word;

      // !important overrides the `td::before { padding: 1em }` that
      // _koop_main.scss applies below 51em.
      &::before {
        content: attr(data-label);
        padding: 0 !important;
        font-weight: bold;
      }
    }

    td:first-child {
      padding-left: $indent;

      &::before {
        display: block;
        margin-left: -$indent;
      }
    }

    td:nth-child(n + 2) {
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 8px;
      padding-left: 2 * $indent;
      border-top: 1px solid colors.$tooltip-border;

      &::before {
        flex: 1 1 auto;
        min-width: 0;
        white-space: normal;
      }

      > a,
      > b {
        flex: 0 0 auto;
        display: inline-block;
      }
    }
  }
}
</style>
