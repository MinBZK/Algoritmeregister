<template>
  <div>
    <SearchBar type="default" @do-search="doSearch" />

    <div class="row container columns no-padding">
      <div class="column-d-3">
        <div>
          <AlgoritmeFilters
            :filter-data="data?.filter_data"
            :selected-filters="data?.selected_filters"
          />
        </div>
      </div>
      <div class="column-d-9">
        <h1>{{ t(`foundResults`, { n: totalCount }) }}</h1>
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
          <div
            class="column-d-6 center-with-pagination"
            :class="{ 'mobile-center': isMobile, 'align-right': !isMobile }"
          >
            <DownloadDropdown
              v-if="!download.selection || download.count > 0"
              :label="
                download.selection
                  ? t('downloadSelectedAlgorithms', download.count)
                  : t('downloadAllAlgorithms')
              "
              :action="{
                currentPublished: algoritmeService.downloadAllUrl(Language.NLD),
                allPublished: algoritmeService.downloadAllPublishedVersionsUrl(
                  Language.NLD
                ),
              }"
              :query="download.selection"
            />
          </div>
        </div>
        <div
          v-if="!loading && algoritmes.length > 0"
          class="result--list result--list__data"
        >
          <ul ref="resultsRef">
            <li
              v-for="(algoritme, index) in algoritmes"
              :key="algoritme.algoritme_id"
            >
              <GenericResultCard
                :set-focus="index == 0 && newFocusIsRequested"
                :algoritme="algoritme"
                :query="query"
                @focus-has-been-set="newFocusIsRequested = false"
              >
              </GenericResultCard>
            </li>
          </ul>
        </div>
        <div v-if="loading" class="result--list result--list__data">
          <ul>
            <li v-for="index in 10" :key="index" class="skeleton-card">
              <SkeletonAlgoritmes />
            </li>
          </ul>
        </div>
        <TablePagination
          v-if="nPages > 1"
          :current-page="+page"
          :page-length="nPages"
          @set-page="(p) => setPage(p)"
        />
        <div v-if="algoritmes.length == 0 && !loading">
          <p>{{ t('algoritmeIndex.noResults.p1') }}</p>
          <ul class="no-results">
            <li>
              {{ t('algoritmeIndex.noResults.l1') }}
            </li>
            <li>
              {{ t('algoritmeIndex.noResults.l2') }}
            </li>
            <li>
              {{ t('algoritmeIndex.noResults.l3') }}
            </li>
          </ul>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Language } from '@/types/algoritme'
import AlgoritmeFilters from '@/components/algoritme/AlgoritmeFilters.vue'
import SkeletonAlgoritmes from '@/components/skeleton/SkeletonAlgoritmes.vue'
import algoritmeService from '@/services/algoritme'

const { t } = useI18n()
const isMobile = useMobileBreakpoint().medium

const {
  data,
  loading,
  totalCount,
  algoritmes,
  page,
  nPages,
  setPage,
  doSearch,
  resultAnnouncement,
  newFocusIsRequested,
  resultsRef,
  query,
} = await useAlgoritmeIndex()

const shownDownload = () => ({
  selection:
    (data.value?.selected_filters?.length ?? 0) > 0
      ? { ...query.value }
      : undefined,
  count: totalCount.value,
})
// Taken once results arrive and kept while the next ones load, so the button
// stays put and always describes the results it was taken from.
const download = ref(shownDownload())
watch(loading, (isLoading) => {
  if (!isLoading) download.value = shownDownload()
})

const { p } = useTextLoader()
const titleTag = computed(() => {
  const search = query.value.searchtext
  if (search) {
    return search + `${p('Algoritmes-overzicht.title-tag-on-append')}`
  } else {
    return p('Algoritmes-overzicht.title-tag')
  }
})

useSeoMeta({
  description: p('Algoritmes-overzicht.meta-description'),
  ogDescription: p('Algoritmes-overzicht.meta-description'),
})

useHead({ title: titleTag })
providePageTitle({
  title: 'Algoritmes-overzicht.title-tag',
  labelType: 'text-loader-index',
})
</script>

<style scoped lang="scss">
.item-header {
  margin-bottom: 15px;
}

.word-break {
  word-break: break-word;
}

.align-right {
  justify-content: right;
}

ul.no-results {
  list-style-image: url(@/assets/images/icons/icon-dart-right-blue.svg);
  line-height: 2 !important;
  padding-left: 3em;
}

li {
  padding: 1em !important;
}

.center-with-pagination {
  display: flex;
  align-items: center;
  justify-content: flex-end;
}

.mobile-center {
  justify-content: center;
}
</style>
