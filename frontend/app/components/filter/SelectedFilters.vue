<template>
  <FilterBlock :title="t('filter.selectedFilters')">
    <div v-for="filter in selectedFilters" :key="filter.key">
      <strong>{{ t('filter.selectedFilter.' + filter.key) }}:</strong> <br />
      <NuxtLink
        class="chosen-filter"
        :aria-label="
          $t('filter.aria/remove', { what: displayValue(filter) }) || ''
        "
        :aria-current="false"
        :to="filterRemoved(filter)"
      >
        {{ displayValue(filter) }}
        <img src="@/assets/images/icons/icon-close.svg" aria-hidden alt="" />
      </NuxtLink>
    </div>
    <template #append-title>
      <NuxtLink
        :to="{ query: { sort_option: SortOption.sortByName } }"
        :aria-current="false"
      >
        {{ t('filter.removeAll') }}
      </NuxtLink>
    </template>
  </FilterBlock>
</template>

<script setup lang="ts">
import type { GenericSelectedFilter, GenericQuery } from '@/types/filter'
import { SortOption } from '@/types/filter'
import { getOpenSourceLabel } from '@/utils/open-source-label'

const { t } = useI18n()

defineProps<{
  selectedFilters: GenericSelectedFilter[]
}>()

const currentQuery = computed(() => useRoute().query as GenericQuery)

const filterRemoved = (filter: GenericSelectedFilter) => {
  const { [filter.key]: _removed, ...query } = currentQuery.value
  return { query }
}

const displayValue = (filter: GenericSelectedFilter) =>
  filter.key === 'open_source' && filter.value
    ? getOpenSourceLabel(filter.value)
    : filter.value
</script>

<style scoped lang="scss">
.chosen-filter {
  width: 100%;
  display: inline-flex;
  flex-wrap: nowrap;
  justify-content: space-between;
  align-items: center;

  img {
    height: 0.75em;
  }
}
</style>
