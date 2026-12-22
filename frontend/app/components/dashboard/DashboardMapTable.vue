<template>
  <div>
    <div class="row">
      <table class="dashboard-map-table">
        <thead>
          <tr>
            <th scope="col">
              <span>{{ t('dashboard.name') }}</span>
            </th>
            <th scope="col">
              {{ t('dashboard.indication') }}
            </th>
            <th scope="col">
              {{ t('dashboard.numberOfMatches') }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in tableData" :key="row.name">
            <td class="word-break">
              <NuxtLink
                :to="orgUrl(row)"
                :aria-label="
                  unescapeI18nParam(
                    t('dashboard.goToOrgPage', { name: row.name })
                  )
                "
              >
                {{ row.name }}
              </NuxtLink>
            </td>
            <td>
              {{ displayIndication(row) }}
            </td>
            <td>
              <b>
                {{ row.number_of_algorithmdescriptions }}
              </b>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { DocumentCount } from '@/services/aggregates'
import { isGroupedMapType } from '@/services/aggregates'
import { unescapeI18nParam } from '@/utils/unescape-i18n-param'

const props = defineProps({
  data: {
    type: Array as PropType<DocumentCount[]>,
    default: () => [],
  },
  organisationType: {
    type: String,
    default: '',
  },
})

const { t } = useI18n()
const localePath = useLocalePath()

// For grouped maps (tax collaborations, jeugdzorgregio's), deduplicate by group
// code so the table shows one row per group rather than one per member municipality.
const tableData = computed<DocumentCount[]>(() => {
  if (isGroupedMapType(props.organisationType)) {
    return [...new Map(props.data.map((r) => [r.code, r])).values()]
  }
  return props.data
})

function orgUrl(row: DocumentCount): string {
  const hasPublications = row.number_of_algorithmdescriptions >= 1
  if ((row.joined && hasPublications) || row.show_page) {
    return localePath('organisatie') + '/' + row.org_id
  }
  if (row.joined) {
    return localePath('/map/organisatie-niet-gepubliceerd')
  }
  return localePath('/map/organisatie-niet-aangesloten')
}

function displayIndication(row: DocumentCount) {
  if (row.number_of_algorithmdescriptions > 0 || row.show_page) {
    return t('dashboard.legendGreen')
  } else if (row.number_of_algorithmdescriptions === 0 && row.joined) {
    return t('dashboard.legendYellow')
  } else {
    return t('dashboard.legendWhite')
  }
}
</script>

<style scoped lang="scss">
.word-break {
  word-break: break-word;
}

.dashboard-map-table {
  margin-top: 30px;
  min-width: auto;
  width: 65%;

  td,
  th {
    padding: 10px;
  }

  th:nth-child(2),
  td:nth-child(2) {
    width: 50%;
  }
  th:nth-child(3),
  td:nth-child(3) {
    width: 80px;
    text-align: right;
  }
}

@media (max-width: 1000px) {
  .dashboard-map-table {
    width: 100%;

    th:nth-child(2),
    td:nth-child(2) {
      width: auto !important;
    }
  }
}
</style>
