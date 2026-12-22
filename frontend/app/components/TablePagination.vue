<template>
  <div>
    <nav
      role="navigation"
      :aria-label="t('pagination.landmarkLabel')"
      :class="isMobile && 'pagination-mobile'"
    >
      <span class="visually-hidden">
        {{
          t('pagination.summary', { current: currentPage, total: pageLength })
        }}
      </span>
      <ul class="pagination-list">
        <li class="prev">
          <button
            type="button"
            class="pagenumber noselect"
            :tabindex="currentPage == 1 ? -1 : 0"
            :class="currentPage == 1 && 'disabled'"
            :aria-disabled="currentPage == 1 ? 'true' : undefined"
            :aria-label="t('pagination.goToPreviousPage')"
            @click="navigate(-1)"
          >
            <NuxtIcon name="mdi:chevron-left" />
          </button>
        </li>
        <template v-for="(pageNumber, index) in range" :key="pageNumber">
          <li
            v-if="index == 1 && pageNumber != 2"
            class="pagenumber-elipsis noselect"
          >
            ...
          </li>
          <li>
            <span
              v-if="pageNumber == currentPage"
              class="pagenumber current-page noselect"
              aria-current="page"
            >
              {{ pageNumber }}
              <span class="visually-hidden">{{
                t('pagination.currentPage')
              }}</span>
            </span>
            <NuxtLink
              v-else
              :to="
                localePath({
                  path: '/' + route.path?.split('/')[2],
                  query: { ...route.query, page: pageNumber.toString() },
                })
              "
              :aria-label="t('pagination.goTo', { n: pageNumber })"
              :aria-current="false"
              class="pagenumber noselect"
              @click=";[$emit('setPage', pageNumber), announcePage(pageNumber)]"
            >
              {{ pageNumber }}
            </NuxtLink>
          </li>
          <li
            v-if="index == range.length - 2 && pageNumber != pageLength - 1"
            class="pagenumber-elipsis noselect"
          >
            ...
          </li>
        </template>
        <li class="next">
          <button
            type="button"
            class="pagenumber noselect"
            :tabindex="props.currentPage == props.pageLength ? -1 : 0"
            :aria-label="t('pagination.goToNextPage')"
            :aria-disabled="
              props.currentPage == props.pageLength ? 'true' : undefined
            "
            :class="props.currentPage == props.pageLength && 'disabled'"
            @click="navigate(1)"
          >
            <NuxtIcon name="mdi:chevron-right" />
          </button>
        </li>
      </ul>
    </nav>
    <div class="visually-hidden" aria-live="polite">
      {{ pageAnnouncer }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { useMobileBreakpoint } from '~~/composables/useMobile'

const props = defineProps<{
  currentPage: number
  pageLength: number
}>()

const isMobile = useMobileBreakpoint().medium
const localePath = useLocalePath()
const route = useRoute()

const emit = defineEmits(['setPage'])

const range = computed(() => {
  const maxPages = 3
  const min = 2
  const _windowMin = props.currentPage - (maxPages - 1) / 2

  let windowMin: number = _windowMin
  if (_windowMin < min) {
    windowMin = min
  } else if (_windowMin + maxPages >= props.pageLength) {
    windowMin = Math.max(min, props.pageLength - maxPages)
  }

  // const windowMin = _windowMin >= min ? _windowMin : min
  const _windowMax = windowMin + maxPages - 1
  const windowMax =
    _windowMax > props.pageLength - 1 ? props.pageLength - 1 : _windowMax

  const arrayLength = 1 + windowMax - windowMin
  const visiblePages: number[] =
    arrayLength > 0
      ? [...Array(arrayLength).keys()].map((v) => v + windowMin)
      : []

  return props.pageLength > 1 ? [1, ...visiblePages, props.pageLength] : [1]
})

const pageAnnouncer = ref()
const navigate = (delta: number) => {
  const newPage = props.currentPage + delta
  if (newPage >= 1 && newPage <= props.pageLength) {
    emit('setPage', props.currentPage + delta)
    pageAnnouncer.value = t('pagination.page') + ' ' + newPage.toString()
  }
}

const announcePage = (pageNumber: number) => {
  pageAnnouncer.value = t('pagination.page') + ' ' + pageNumber.toString()
}
const { t } = useI18n()
</script>

<style scoped lang="scss">
@use '/assets/styles/colors' as colors;
nav {
  display: inline-block;
}

.pagination-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: inline-block;
}

.pagination-list li {
  display: inline-block;
  margin: 0;
  padding: 0;
  list-style: none;
}

.pagenumber {
  padding: 0.5em;
  margin: 0.5em;
  background-color: colors.$tertiary;
  cursor: pointer;
  display: inline-block;
  text-decoration: none;
}

button.pagenumber {
  border: none;
  font: inherit;
  color: inherit;
}

.pagenumber:hover:not(.disabled):not(.current-page) {
  background-color: colors.$secondary;
}

.current-page {
  background-color: colors.$primary;
  color: white;
  cursor: not-allowed;
}

.pagenumber.disabled {
  color: colors.$secondary;
  cursor: not-allowed;
}

.pagenumber-elipsis {
  display: inline-block;
}

.pagination-mobile {
  display: block;
  text-align: center;
  font-size: 91%;
}
</style>
