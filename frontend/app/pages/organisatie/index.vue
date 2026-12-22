<template>
  <div>
    <SearchBar
      type="default"
      placeholder-hint="Zoekbalk.hintOrganisatie"
      keypath="searchExplanationOrganisations"
      :total-count="nOrganisations.data.value"
      @do-search="doSearch"
    />

    <div class="row container columns no-padding">
      <div class="column-d-3">
        <div>
          <OrganisationFilters
            :filter-data="data?.filter_data"
            :selected-filters="data?.selected_filters"
            title="Filters"
          />
        </div>
      </div>
      <div class="column-d-9">
        <h1>{{ t(`foundResultsOrganisations`, { n: totalCount }) }}</h1>
        <div aria-live="polite" aria-atomic="true" class="visually-hidden">
          {{ resultAnnouncement }}
        </div>
        <div class="row container columns no-padding">
          <div class="column-d-6">
            <TablePagination
              v-if="nPages > 1"
              :current-page="+page"
              :page-length="nPages"
              @set-page="(p) => setPage(p)"
            />
          </div>
        </div>
        <div class="org-result-list">
          <div v-if="loading">
            <div
              v-for="index in 10"
              :key="index"
              class="skeleton-organisations"
            ></div>
          </div>
          <div v-else ref="orgResultsContainer">
            <div
              v-for="organisation in organisations"
              :key="organisation.org_id"
              class="org-result"
            >
              <NuxtLink
                :to="
                  localePath({
                    path: `/organisatie/${organisation.org_id}`,
                  })
                "
                class="org-name"
              >
                {{ organisation.name }}</NuxtLink
              >
              <div class="org-count">
                {{ organisation.count ? organisation.count : '-' }}
              </div>
            </div>
          </div>
        </div>
        <TablePagination
          v-if="nPages > 1"
          :current-page="+page"
          :page-length="nPages"
          @set-page="(p) => setPage(p)"
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import OrganisationFilters from '@/components/organisation/OrganisationFilters.vue'

const { t } = useI18n()
const localePath = useLocalePath()

const {
  data,
  loading,
  totalCount,
  organisations,
  page,
  nPages,
  nOrganisations,
  setPage,
  doSearch,
  resultAnnouncement,
  orgResultsContainer,
  query,
} = await useOrganisatieIndex()

const { p } = useTextLoader()
useSeoMeta({
  description: p('Organisatie-overzicht.meta-description'),
  ogDescription: p('Organisatie-overzicht.meta-description'),
})

const titleTag = computed(() => {
  const search = query.value.searchtext
  if (search) {
    return search + `${p('Organisatie-overzicht.title-tag-on-append')}`
  } else {
    return p('Organisatie-overzicht.title-tag')
  }
})

useHead({ title: titleTag })
providePageTitle({
  title: 'Organisatie-overzicht.title-tag',
  labelType: 'text-loader-index',
})
</script>

<style scoped lang="scss">
.org-result-list {
  margin-bottom: 1em;
}

.org-result-list-skeleton {
  min-height: 2em;
}

.org-result {
  margin-left: 0.5em;
  display: flex;
  justify-content: space-between;
}
@media (min-width: 700px) {
  .org-result {
    width: 60%;
  }
}

.org-name:not(:focus) {
  border: 0px !important;
}
</style>
