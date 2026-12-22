import { Language } from '@/types/algoritme'
import algoritmeService from '@/services/algoritme'
import organisationService from '@/services/organisation'
import type { AlgoritmeQuery } from '@/types/filter/algoritme'

const PAGE_LENGTH = '10'

/**
 * Encapsulates data-fetching, pagination, search, and focus/live-region logic
 * for the algoritme index page.
 *
 * Returns the full data needed by the page template plus imperative helpers.
 */
export const useAlgoritmeIndex = async () => {
  const { t } = useI18n()
  const router = useRouter()
  const localePath = useLocalePath()
  const route = useRoute()

  const query = computed(() => route.query as AlgoritmeQuery)
  const language = computed(() => Language.NLD)

  const requestQuery = computed(() => ({
    ...query.value,
    page: query.value.page || '1',
    limit: query.value.limit || PAGE_LENGTH,
  }))

  // Destructure synchronously so lifecycle hooks below register against the
  // current component instance. The shared promise is awaited at the end of
  // setup so SSR still blocks on first-fetch completion.
  const asyncData = useAsyncData(
    () => `algoritme-index-${language.value}-${route.fullPath}`,
    () => algoritmeService.fetchAll(requestQuery.value, language.value)
  )
  const { data, pending } = asyncData

  const loading = computed(() => pending.value)
  const page = computed(() => query.value.page || '1')
  const totalCount = computed(() => data.value?.total_count || 0)
  const algoritmes = computed(() => data.value?.results || [])
  const nPages = computed(() => Math.ceil(totalCount.value / +PAGE_LENGTH))

  const setPage = (newPage: number) => {
    router.push(
      localePath({ query: { ...query.value, page: newPage.toString() } })
    )
    scroll(0, 0)
  }

  // Result-count text for the page's visually-hidden aria-live region. Kept
  // separate from the <h1> so the heading keeps its heading role (WCAG 1.3.1):
  // a heading is not a live region. Empty on first render so the count is not
  // read twice — the <h1> already carries it — and filled once results change.
  const announcementNonce = ref<number>(0)
  const resultAnnouncement = computed(() => {
    if (announcementNonce.value === 0) return ''
    // The alternating trailing NBSP makes two searches that return the same
    // count register as changed text, which a live region needs to re-announce.
    const alternatingSuffix = announcementNonce.value % 2 === 0 ? '\u00A0' : ''
    return t('foundResults', { n: totalCount.value }) + alternatingSuffix
  })
  // Last count already announced, seeded with the SSR count so a first filter
  // change is measured against what the user is actually looking at.
  const lastAnnouncedCount = ref<number>(totalCount.value)
  // Set by doSearch: a submitted search is always announced, even when it
  // happens to return the same number of results as the previous one.
  const searchWasSubmitted = ref(false)
  // Cross-page navigation: focus was requested (e.g. arriving from homepage)
  const newFocusIsRequested = ref<boolean>(false)
  // Same-page search: focus first result after new data has loaded
  const shouldFocusFirstResult = ref(false)
  const resultsRef = ref<HTMLElement | null>(null)

  const announceResultCount = () => {
    lastAnnouncedCount.value = totalCount.value
    announcementNonce.value++
  }

  // Same-page search: focus first result once the loading watcher sees !loading
  // and new result cards are in the DOM (flush:'post' ensures v-if re-render is done).
  watch(
    loading,
    async (isLoading) => {
      if (isLoading) return
      // Announce a submitted search, or any refetch that changed the total.
      // Paging through an unchanged result set stays silent — re-announcing
      // "x resultaten gevonden" there would imply a new search had run.
      if (
        searchWasSubmitted.value ||
        totalCount.value !== lastAnnouncedCount.value
      ) {
        searchWasSubmitted.value = false
        announceResultCount()
      }
      if (shouldFocusFirstResult.value) {
        shouldFocusFirstResult.value = false
        await nextTick()
        const firstLink = resultsRef.value?.querySelector(
          'a.result--title'
        ) as HTMLElement
        firstLink?.focus()
      }
    },
    { flush: 'post' }
  )

  // Cross-page navigation: arriving with a pre-filled query renders SSR data, so
  // no loading transition fires — announce manually. The delay gives NVDA time to
  // register the live region before its text changes.
  onMounted(() => {
    if (query.value.searchtext || query.value.organisation) {
      newFocusIsRequested.value = true
      setTimeout(announceResultCount, 300)
    }
  })

  await asyncData

  const doSearch = async (searchtext: string) => {
    const response = searchtext
      ? await organisationService.getFullNameOrganisation(
          searchtext,
          Language.NLD
        )
      : null
    const newQuery = {
      ...(response
        ? {
            ...query.value,
            organisation: response.organisations[0]?.org_id ?? undefined,
            include_children: response.organisations[0]?.org_id
              ? 'true'
              : undefined,
            searchtext: undefined,
            page: '1',
          }
        : {
            ...query.value,
            searchtext: searchtext || undefined,
            page: '1',
          }),
    }
    router.push(localePath({ query: newQuery }))

    // Flags for the loading watcher above — it will announce the new count and
    // focus the first card once they are in the DOM.
    searchWasSubmitted.value = true
    shouldFocusFirstResult.value = true
  }

  return {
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
  }
}
