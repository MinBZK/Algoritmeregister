<template>
  <ul v-if="children?.length" class="nested">
    <li v-for="child in children" :key="child.key" class="filter-list">
      <div class="filter-row">
        <button
          type="button"
          class="toggle-children"
          :class="{
            'is-hidden': !(isOrgOverview || isAlgoritmeHierarchy),
            invisible:
              (isOrgOverview || isAlgoritmeHierarchy) && !child.has_children,
            disabled: !isOrgOverview && !isAlgoritmeHierarchy,
          }"
          :aria-expanded="child.isOpen"
          :aria-label="$t('filter.expandChildren', { what: child.label })"
          @click.stop="child.has_children && handleClick(child)"
        >
          {{ child.has_children ? (child.isOpen ? '-' : '+') : '' }}
        </button>
        <a
          class="filter-options"
          tabindex="0"
          :aria-label="$t('filter.goToOrg', { what: child.label })"
          @click="goToOrg(child)"
          @keydown.enter="goToOrg(child)"
          @keydown.space.prevent="goToOrg(child)"
        >
          {{ child.label }}
          <span class="filter-option-count">{{ child.count }}</span>
        </a>
      </div>
      <RecursiveChildren
        v-if="child.children?.length && child.isOpen"
        :children="child.children"
        :is-org-overview="isOrgOverview"
        :is-algoritme-hierarchy="isAlgoritmeHierarchy"
      />
    </li>
  </ul>
</template>

<script setup lang="ts">
import { Language } from '@/types/algoritme'
import type { FilterData } from '@/types/filter'
import organisationService from '@/services/organisation'
import type { OrganisationRelationHierarchy } from '@/types/organisation'
const localePath = useLocalePath()

const props = defineProps<{
  children: FilterData[]
  isOrgOverview: boolean
  isAlgoritmeHierarchy: boolean
}>()

const router = useRouter()
const route = useRoute()
const language = computed(() => Language.NLD)

const goToOrg = (child: FilterData) => {
  if (props.isAlgoritmeHierarchy) {
    router.push({
      query: {
        ...route.query,
        organisation: child.key,
        include_children: 'true',
        page: '1',
      },
    })
  } else {
    router.push({ path: localePath(`/organisatie/${child.key}`) })
  }
}

const handleClick = async (child: FilterData) => {
  if (child.has_children) {
    // Always fetch fresh data when expanding to get updated counts
    const data = await organisationService.fetchOrgChildrenById(
      language.value,
      child.key
    )
    if (!data?.children) return
    child.children = data.children.map((c: OrganisationRelationHierarchy) => ({
      key: c.org_id,
      label: c.name ?? '',
      count: c.count ?? 0,
      has_children: c.has_children ?? undefined,
    }))
  }
  if (child.children && child.children.length > 0) {
    child.isOpen = !child.isOpen
  } else {
    goToOrg(child)
  }
}
</script>
<style scoped lang="scss">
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

.invisible {
  visibility: hidden;
}

.disabled {
  pointer-events: none;
}
</style>
