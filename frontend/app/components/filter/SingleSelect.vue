<template>
  <div aria-live="polite" aria-atomic="true" class="visually-hidden">
    {{ filterAnnouncement }}
  </div>
  <FilterBlock
    v-model:read-more="readMore"
    :title="t('filter.choose', { what: t(`filter.${queryKey}`) })"
    disable-dropdown
    :enable-read-more="shownOptions.length != sortedOptions.length"
    :enable-read-less="enableReadLess"
    :more-options-button="sortedOptions.length > props.maxSize ? true : false"
  >
    <ul
      class="no-padding-left"
      :aria-label="t('filter.choose', { what: t(`filter.${queryKey}`) })"
    >
      <li
        v-if="isAlgoritmeHierarchy && selectedEntry"
        class="filter-list selected-org-entry"
      >
        <div class="filter-row">
          <span class="toggle-children toggle-children--static">-</span>
          <span
            class="filter-options filter-options--selected"
            aria-current="true"
          >
            <span>{{ selectedEntry.label }}</span>
            <span class="filter-option-count">{{
              selectedEntry.count ?? selectedEntryCount
            }}</span>
          </span>
        </div>
      </li>
      <li
        v-for="option in shownOptions"
        :key="option.key"
        class="filter-list"
        :class="{ 'child-entry': isAlgoritmeHierarchy && selectedEntry }"
      >
        <div class="filter-row">
          <button
            type="button"
            class="toggle-children"
            :class="{
              'is-hidden': !(isOrgOverview || isAlgoritmeHierarchy),
              invisible:
                (isOrgOverview || isAlgoritmeHierarchy) && !option.has_children,
              disabled: !isOrgOverview && !isAlgoritmeHierarchy,
            }"
            :aria-expanded="option.isOpen"
            :aria-label="$t('filter.expandChildren', { what: option.label })"
            @click.stop="
              option.has_children &&
              (isOrgOverview || isAlgoritmeHierarchy) &&
              toggleChildren(option)
            "
          >
            {{ option.has_children ? (option.isOpen ? '-' : '+') : '' }}
          </button>
          <a
            ref="filterListItems"
            :tabindex="0"
            class="filter-options"
            :aria-label="$t('filter.aria/add', { what: option.label })"
            @click="
              isAlgoritmeHierarchy
                ? filterByOrg(option)
                : isOrgOverview
                  ? goToOrg(option)
                  : addNewQueryToRoute(option)
            "
            @keydown.enter="
              isAlgoritmeHierarchy
                ? filterByOrg(option)
                : isOrgOverview
                  ? goToOrg(option)
                  : addNewQueryToRoute(option)
            "
            @keydown.space.prevent="
              isAlgoritmeHierarchy
                ? filterByOrg(option)
                : isOrgOverview
                  ? goToOrg(option)
                  : addNewQueryToRoute(option)
            "
          >
            <span>
              {{ option.label }}
            </span>
            <span class="filter-option-count">
              {{ option.count }}
            </span>
          </a>
        </div>
        <RecursiveChildren
          v-if="option.isOpen && option.children"
          :children="option.children"
          :is-org-overview="isOrgOverview"
          :is-algoritme-hierarchy="isAlgoritmeHierarchy"
        />
      </li>
    </ul>
    <template
      v-if="
        (queryKey === SortableFilter.organisation && shownOptions.length > 1) ||
        (queryKey === SortableFilter.provider && shownOptions.length > 1)
      "
      #prefix-content
    >
      <FilterSortOption @sort="handleSort" />
    </template>
  </FilterBlock>
</template>

<script setup lang="ts">
import { Language } from '@/types/algoritme'
import RecursiveChildren from './RecursiveChildren.vue'
import type { FilterData, GenericQuery } from '@/types/filter'
import { SortableFilter, SortOption } from '@/types/filter/index'
import organisationService from '@/services/organisation'
import type { OrganisationRelationHierarchy } from '@/types/organisation'

const props = withDefaults(
  defineProps<{
    options: FilterData[]
    queryKey: keyof GenericQuery
    enableReadMore?: boolean
    enableReadLess?: boolean
    maxSize?: number
    selectedEntry?: { key: string; label: string; count?: number }
  }>(),
  {
    maxSize: 7,
    selectedEntry: undefined,
  }
)

const { t } = useI18n()
const localePath = useLocalePath()
const router = useRouter()
const route = useRoute()

const query = computed(() => route.query as GenericQuery)
const language = computed(() => Language.NLD)

const filterListItems = ref<HTMLElement[]>([])
const localOptions = ref<FilterData[]>([])
const autoExpandedChildren = ref<FilterData[]>([])
const readMore = ref<boolean>(true)

type SortCode = (typeof SortOption)[keyof typeof SortOption]
const currentSort = ref<SortCode>(SortOption.sortByNumber)

const countsByKey = computed<Record<string, number>>(() =>
  Object.fromEntries(props.options.map((o) => [o.key, o.count]))
)

const fetchAutoExpandedChildren = async () => {
  if (!props.selectedEntry || !isAlgoritmeHierarchy.value) {
    autoExpandedChildren.value = []
    return
  }
  const data = await organisationService.fetchOrgChildrenById(
    language.value,
    props.selectedEntry.key
  )
  if (!data?.children) return
  autoExpandedChildren.value = data.children.map(
    (child: OrganisationRelationHierarchy) => ({
      key: child.org_id,
      label: child.name ?? '',
      count: countsByKey.value[child.org_id] ?? child.count ?? 0,
      has_children: child.has_children ?? undefined,
      isOpen: false,
      children: undefined,
    })
  )
}

const toggleChildren = async (option: FilterData) => {
  const searchBase =
    autoExpandedChildren.value.length > 0
      ? autoExpandedChildren.value
      : localOptions.value
  const localOption = searchBase.find((o) => o.key === option.key)
  if (!localOption) return

  if (!localOption.children) {
    const data = await organisationService.fetchOrgChildrenById(
      language.value,
      option.key
    )
    if (!data?.children) return
    localOption.children = data.children.map(
      (child: OrganisationRelationHierarchy) => ({
        key: child.org_id,
        label: child.name ?? '',
        count: child.count ?? 0,
        has_children: child.has_children ?? undefined,
      })
    )

    if (localOption.children && localOption.children?.length > 0) {
      localOption.isOpen = !localOption.isOpen
    } else {
      router.push({ path: localePath(`/organisatie/${option.key}`) })
    }
  } else {
    localOption.isOpen = !localOption.isOpen
  }
}

const filterAnnouncement = ref('')

const addNewQueryToRoute = (option: FilterData) => {
  filterAnnouncement.value = t('filter.aria/applied', { what: option.label })
  const newQuery: GenericQuery = { ...query.value, page: '1' }
  newQuery[props.queryKey] = option.key
  router.push({ query: newQuery }).then(() => {
    nextTick(() => {
      filterAnnouncement.value = ''
    })
  })
}

const goToOrg = (option: FilterData) => {
  router.push({ path: localePath(`/organisatie/${option.key}`) })
}

const handleSort = (sortType: SortCode) => {
  currentSort.value = sortType
}

const selectedEntryCount = computed(() =>
  props.options.reduce((sum, o) => sum + o.count, 0)
)

const sortedOptions = computed(() => {
  let base =
    autoExpandedChildren.value.length > 0
      ? autoExpandedChildren.value
      : localOptions.value
  if (props.selectedEntry) {
    base = base.filter((o) => o.key !== props.selectedEntry!.key)
  }
  if (currentSort.value === SortOption.sortByNumber) {
    return [...base].sort((a, b) => b.count - a.count)
  } else {
    return [...base].sort((a, b) => a.label.localeCompare(b.label))
  }
})

const shownOptions = computed(() => {
  const base = sortedOptions.value
  if (base.length > props.maxSize && props.enableReadMore && readMore.value) {
    return base.slice(0, props.maxSize)
  } else {
    return base
  }
})

const isOrgOverview = computed(
  () =>
    props.queryKey === SortableFilter.organisation &&
    route.path.includes('/organisatie')
)

const isAlgoritmeHierarchy = computed(
  () =>
    props.queryKey === SortableFilter.organisation &&
    route.path.includes('/algoritme')
)

const filterByOrg = (option: FilterData) => {
  filterAnnouncement.value = t('filter.aria/applied', { what: option.label })
  const newQuery: GenericQuery = {
    ...query.value,
    page: '1',
    organisation: option.key,
    include_children: 'true',
    organisation_count: String(option.count),
  }
  router.push({ query: newQuery }).then(() => {
    nextTick(() => {
      filterAnnouncement.value = ''
    })
  })
}

watch(
  () => shownOptions.value.length,
  (newLength) => {
    if (
      newLength === props.options.length &&
      props.options.length > props.maxSize
    ) {
      nextTick(() => {
        const item = filterListItems.value[props.maxSize]
        if (item) {
          item.focus()
        }
      })
    } else if (
      filterListItems.value.length > 0 &&
      props.options.length > props.maxSize
    ) {
      const firstItem = filterListItems.value[0]
      if (firstItem) {
        firstItem.focus()
      }
    }
  }
)

watch(
  () => props.options,
  (val) => {
    localOptions.value = val.map((o) => ({
      ...o,
      has_children: o.has_children,
      isOpen: false,
      children: undefined,
    }))
  },
  { immediate: true }
)

watch(
  [() => props.selectedEntry, isAlgoritmeHierarchy],
  () => fetchAutoExpandedChildren(),
  { immediate: true }
)
</script>

<style scoped lang="scss">
.no-padding-left {
  padding-left: 0;
}

.filter-options {
  width: 100%;
  display: inline-flex;
  flex-wrap: nowrap;
  justify-content: space-between;
  align-items: center;
  cursor: pointer;
}

.filter-option-count {
  margin-left: 0.5em;
  white-space: nowrap;
}

.filter-list {
  list-style: none;
}

.filter-row {
  display: flex;
  align-items: center;
  gap: 0.25em;
}

.toggle-children {
  cursor: pointer;
  user-select: none;
  width: 0.5em;
  display: inline-flex;
  justify-content: center;
  align-items: center;
  /* Native <button> resets, so it renders exactly as the <span> did. */
  padding: 0;
  background-color: transparent;
  border: none;
  font: inherit;
  color: inherit;
}

.toggle-children--static {
  cursor: default;
}

.invisible {
  visibility: hidden;
}

.disabled {
  pointer-events: none;
}

.filter-options--selected {
  cursor: default;
  pointer-events: none;
}

.child-entry {
  padding-left: 0.75em;
}
</style>
