<template>
  <div class="filter-buttons">
    <button
      v-for="filter in selectedFilters"
      :key="filter.key"
      class="button"
      :aria-label="$t('filter.aria/remove', { what: displayValue(filter) })"
      @click="removeQueryOnRoute(filter)"
    >
      <span>{{ displayValue(filter) }}</span>
      <img src="@/assets/images/icons/icon-cross-primary-darker.svg" alt="" />
    </button>
  </div>
</template>

<script setup lang="ts">
import type { GenericQuery, GenericSelectedFilter } from '~/types/filter'
import { getOpenSourceLabel } from '~/utils/open-source-label'

defineProps<{
  selectedFilters: GenericSelectedFilter[]
}>()

const currentQuery = computed(() => useRoute().query as GenericQuery)
const router = useRouter()
const removeQueryOnRoute = (filter: GenericSelectedFilter) => {
  const { [filter.key]: _removed, ...query } = currentQuery.value
  router.push({ query })
}

const displayValue = (filter: GenericSelectedFilter) =>
  filter.key === 'open_source' && filter.value
    ? getOpenSourceLabel(filter.value)
    : filter.value
</script>

<style scoped lang="scss">
.filter-buttons:first-child {
  margin-left: 0;
}

.button {
  padding: 0.6em;
  display: inline-flex;
  align-items: center;
  border-radius: 8px;

  img {
    margin-top: -0.15em;
    margin-left: 0.5em;
    height: 0.6em;
  }
}
</style>
