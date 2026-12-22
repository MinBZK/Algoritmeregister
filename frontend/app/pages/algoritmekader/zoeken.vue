<template>
  <div class="container row">
    <h1 v-if="q">
      {{ t('akSearch.foundResults', totalCount) }}
      {{ t('akSearch.forQuery') }} ‘{{ q }}’
    </h1>
    <h1 v-else>{{ t('akSearch.pageTitle') }}</h1>
    <div aria-live="polite" aria-atomic="true" class="visually-hidden">
      {{ resultAnnouncement }}
    </div>
    <div class="row container columns no-padding">
      <div class="column-d-6">
        <TablePagination
          v-if="nPages > 1"
          :current-page="page"
          :page-length="nPages"
          @set-page="(p: number) => setPage(p)"
        />
      </div>
    </div>
    <div
      v-if="!loading && pageResults.length > 0"
      class="result--list result--list__data"
    >
      <ul ref="resultsRef">
        <li v-for="(result, index) in pageResults" :key="result.url">
          <AkResultCard
            :result="result"
            :set-focus="index == 0 && newFocusIsRequested"
            @focus-has-been-set="newFocusIsRequested = false"
          />
        </li>
      </ul>
    </div>
    <div v-if="loading" class="result--list result--list__data">
      <ul>
        <li v-for="index in 5" :key="index" class="skeleton-card">
          <SkeletonAlgoritmes />
        </li>
      </ul>
    </div>
    <TablePagination
      v-if="nPages > 1"
      :current-page="page"
      :page-length="nPages"
      @set-page="(p: number) => setPage(p)"
    />
    <div v-if="q && pageResults.length == 0 && !loading">
      <p>{{ t('akSearch.noResults.p1') }}</p>
      <ul class="no-results">
        <li>{{ t('akSearch.noResults.l1') }}</li>
        <li>{{ t('akSearch.noResults.l2') }}</li>
        <li>{{ t('akSearch.noResults.l3') }}</li>
      </ul>
    </div>
  </div>
</template>

<script setup lang="ts">
import AkResultCard from '@/components/algoritmekader/AkResultCard.vue'
import SkeletonAlgoritmes from '@/components/skeleton/SkeletonAlgoritmes.vue'
import { useAkSearch } from '~~/composables/useAkSearch'
import { providePageTitle } from '~~/utils'

definePageMeta({ layout: 'algoritmekader' })

const { t } = useI18n()

const {
  q,
  page,
  loading,
  totalCount,
  nPages,
  pageResults,
  setPage,
  resultAnnouncement,
  newFocusIsRequested,
  resultsRef,
} = await useAkSearch()

useHead({
  title: computed(() =>
    q.value
      ? `${q.value} - ${t('akSearch.pageTitle')}`
      : t('akSearch.pageTitle')
  ),
})
useSeoMeta({ robots: 'noindex, follow' })
providePageTitle({ title: t('akSearch.pageTitle'), labelType: 'plain-text' })
</script>

<style scoped lang="scss">
ul.no-results {
  list-style-image: url(@/assets/images/icons/icon-dart-right-blue.svg);
  line-height: 2 !important;
  padding-left: 3em;
}

li {
  padding: 1em !important;
}
</style>
