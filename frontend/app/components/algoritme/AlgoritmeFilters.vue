<template>
  <div v-if="filterData && selectedFilters">
    <template v-if="!isMobile">
      <FilterSelectedFilters
        v-if="selectedFilters.length"
        :selected-filters="selectedFilters"
        class="selected-filter"
      />
      <template v-for="[key, thisFilterData] in filterDataEntries" :key="key">
        <FilterSingleSelect
          v-if="
            key === SortableFilter.organisation
              ? shouldShowOrgFilter
              : !filterConfig[key]?.isActive && thisFilterData?.length > 0
          "
          :query-key="key"
          :options="thisFilterData"
          :selected-entry="
            key === SortableFilter.organisation ? selectedOrg : undefined
          "
          enable-read-more
          enable-read-less
          :max-size="filterConfig[key]?.maxSize"
        />
      </template>
    </template>
    <template v-else>
      <div class="mobile-filters">
        <FilterMobileFilter>
          <h2 id="mobileFilterTitle">{{ t('filtersHeading') }}</h2>
          <FilterSelectedFilters
            v-if="selectedFilters.length"
            :selected-filters="selectedFilters"
            class="selected-filter"
          />
          <template v-for="[key, value] in filterDataEntries" :key="key">
            <FilterSingleSelect
              v-if="
                key === SortableFilter.organisation
                  ? shouldShowOrgFilter
                  : !filterConfig[key].isActive && value?.length > 0
              "
              :query-key="key"
              :options="value"
              :selected-entry="
                key === SortableFilter.organisation ? selectedOrg : undefined
              "
              enable-read-more
              enable-read-less
              :max-size="filterConfig[key].maxSize"
            />
          </template>
        </FilterMobileFilter>
        <FilterMobileSelectedFilters :selected-filters="selectedFilters" />
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { useMobileBreakpoint } from '@/composables/useMobile'
import { SortableFilter } from '@/types/filter'
import type { FilterData } from '@/types/filter'
import type {
  AlgoritmeFilterData,
  AlgoritmeSelectedFilter,
} from '@/types/filter/algoritme'
import { getOpenSourceLabel } from '@/utils/open-source-label'

const props = defineProps<{
  selectedFilters?: AlgoritmeSelectedFilter[]
  filterData?: AlgoritmeFilterData
}>()

const { t } = useI18n()
const isMobile = useMobileBreakpoint().medium
const route = useRoute()

interface FilterConfig {
  isActive: boolean
  maxSize: number
}

// Type-casting here so that the v-for does not give errors.
const filterDataEntries = computed(() => {
  if (!props.filterData) return []
  const entries = Object.entries(props.filterData) as [
    keyof AlgoritmeFilterData,
    FilterData[],
  ][]
  return entries.map(
    ([key, options]): [keyof AlgoritmeFilterData, FilterData[]] =>
      key === 'open_source'
        ? [
            key,
            options.map((option) => ({
              ...option,
              label: getOpenSourceLabel(option.key),
            })),
          ]
        : [key, options]
  )
})

const selectedOrg = computed(() => {
  const key = route.query.organisation as string | undefined
  const label = props.selectedFilters?.find(
    (f) => f.key === SortableFilter.organisation
  )?.value
  const count = route.query.organisation_count
    ? Number(route.query.organisation_count)
    : undefined
  return key && label ? { key, label, count } : undefined
})

const shouldShowOrgFilter = computed(() => {
  if (!filterConfig.value.organisation.isActive) return true
  if (!selectedOrg.value) return false
  const orgOptions = props.filterData?.organisation ?? []
  return orgOptions.some((o) => o.key !== selectedOrg.value!.key)
})

const filterConfig = computed(
  (): Record<keyof AlgoritmeFilterData, FilterConfig> => {
    const base = {
      impact_assessment: { isActive: false, maxSize: 3 },
      organisation: { isActive: false, maxSize: 3 },
      organisationtype: { isActive: false, maxSize: 3 },
      publicationcategory: { isActive: false, maxSize: 3 },
      status: { isActive: false, maxSize: 3 },
      category: { isActive: false, maxSize: 3 },
      provider: { isActive: false, maxSize: 3 },
      relatie_ministerie: { isActive: false, maxSize: 3 },
      open_source: { isActive: false, maxSize: 3 },
    }
    props.selectedFilters?.forEach((selectedFilter) => {
      if (selectedFilter.key === 'searchtext') return
      if (!(selectedFilter.key in base)) return
      base[selectedFilter.key as keyof AlgoritmeFilterData].isActive = true
    })
    return base
  }
)
</script>

<style scoped lang="scss">
.selected-filter {
  margin-bottom: 0.5em;
}

.mobile-filters {
  margin-bottom: 1.25em;
}
</style>
