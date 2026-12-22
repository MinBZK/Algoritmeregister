<template>
  <div>
    <br />
    <button class="button-table base-map-button" @click="toggleView">
      {{
        showTable ? t('dashboard.showTreemap') : t('dashboard.showDatatable')
      }}
    </button>
    <div aria-live="polite" class="sr-only">{{ liveMessage }}</div>
    <br /><br />

    <div v-if="showTable">
      <table class="zbo-table">
        <thead>
          <tr>
            <th scope="col">{{ t('dashboard.name') }}</th>
            <th scope="col" class="count-col">
              {{ t('dashboard.numberOfMatches') }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in sortedData" :key="row.org_id">
            <td>
              <NuxtLink
                v-if="row.count > 0"
                :to="orgUrl(row)"
                :aria-label="
                  unescapeI18nParam(
                    t('dashboard.goToOrgPage', { name: row.name })
                  )
                "
                >{{ row.name }}
              </NuxtLink>
              <span v-else>{{ row.name }}</span>
            </td>
            <td class="count-col">
              <b>{{ row.count }}</b>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <ClientOnly v-else>
      <!-- Set USE_HIGHCHARTS to false to switch to the d3 implementation -->
      <dashboard-zbo-treemap-highcharts v-if="USE_HIGHCHARTS" :data="data" />
      <dashboard-zbo-treemap-d3 v-else :data="data" />
    </ClientOnly>
  </div>
</template>

<script setup lang="ts">
import type { ZboCount } from '@/types/dashboard'
import { unescapeI18nParam } from '@/utils/unescape-i18n-param'

// ← flip this to switch between Highcharts and d3-hierarchy
const USE_HIGHCHARTS = false

const props = defineProps<{ data: ZboCount[] }>()
const { t } = useI18n()

const showTable = ref(true)
const liveMessage = ref('')
const localePath = useLocalePath()

onMounted(() => {
  showTable.value = false
})

function toggleView() {
  showTable.value = !showTable.value
  liveMessage.value = showTable.value
    ? t('dashboard.datatableShown')
    : t('dashboard.treemapShown')
}

function orgUrl(row: ZboCount): string {
  return localePath('organisatie') + '/' + row.org_id
}

const sortedData = computed(() =>
  [...props.data].sort((a, b) => b.count - a.count)
)
</script>

<style scoped lang="scss">
.zbo-table {
  margin-top: 10px;
  width: 65%;
  min-width: auto;

  td,
  th {
    padding: 10px;
    overflow-wrap: break-word;
  }
}

.count-col {
  width: 120px;
  text-align: right;
}

@media (max-width: 900px) {
  .zbo-table {
    width: 100%;
  }
}
</style>
