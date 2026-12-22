import { Language } from '@/types/algoritme'
import organisationService from '@/services/organisation'
import type { OrganisationQuery } from '@/types/filter/organisation'

const PAGE_LENGTH = '10'

/**
 * Encapsulates data-fetching, pagination, search, and focus logic
 * for the organisatie index page.
 *
 * Returns the full data needed by the page template plus imperative helpers.
 */
export const useOrganisatieIndex = async () => {
  const { t } = useI18n()
  const router = useRouter()
  const localePath = useLocalePath()
  const route = useRoute()

  const query = computed(() => route.query as OrganisationQuery)
  const language = computed(() => Language.NLD)

  const requestQuery = computed(() => ({
    ...query.value,
    page: query.value.page || '1',
    limit: query.value.limit || PAGE_LENGTH,
  }))

  // Destructure synchronously so the watch below registers against the current
  // component instance. Both awaits are deferred to the end of setup so SSR
  // still blocks on initial fetches.
  const asyncData = useAsyncData(
    () => `organisation-index-${language.value}-${route.fullPath}`,
    () => organisationService.fetchMany(requestQuery.value, language.value)
  )
  const { data, pending } = asyncData

  const loading = computed(() => pending.value)
  const page = computed(() => query.value.page || '1')
  const totalCount = computed(() => data.value?.total_count || 0)
  const organisations = computed(() => data.value?.results || [])
  const nPages = computed(() =>
    Math.ceil(totalCount.value / +(query.value.limit || PAGE_LENGTH))
  )

  const nOrganisationsPromise = organisationService.getCountOrganisation(
    Language.NLD
  )

  const setPage = (newPage: number) => {
    router.push(
      localePath({ query: { ...query.value, page: newPage.toString() } })
    )
    scroll(0, 0)
  }

  const newFocusIsRequested = ref(false)
  const orgResultsContainer = ref<HTMLElement | null>(null)

  // Result-count text for the page's visually-hidden aria-live region. Kept
  // separate from the <h1> so the heading keeps its heading role (WCAG 1.3.1):
  // a heading is not a live region. Empty on first render so the count is not
  // read twice — the <h1> already carries it — and filled once results change.
  const announcementNonce = ref<number>(0)
  const resultAnnouncement = computed(() => {
    if (announcementNonce.value === 0) return ''
    // The alternating trailing NBSP makes two searches that return the same
    // count register as changed text, which a live region needs to re-announce.
    const alternatingSuffix = announcementNonce.value % 2 === 0 ? ' ' : ''
    return (
      t('foundResultsOrganisations', { n: totalCount.value }) +
      alternatingSuffix
    )
  })

  // Last count already announced, seeded with the SSR count so a first filter
  // change is measured against what the user is actually looking at.
  const lastAnnouncedCount = ref<number>(totalCount.value)
  // Set by doSearch: a submitted search is always announced, even when it
  // happens to return the same number of results as the previous one.
  const searchWasSubmitted = ref(false)

  watch(
    loading,
    async (isLoading) => {
      if (isLoading) return
      // Announce a submitted search, or any refetch that changed the total.
      // Paging through an unchanged result set stays silent — re-announcing
      // "x organisaties gevonden" there would imply a new search had run.
      if (
        searchWasSubmitted.value ||
        totalCount.value !== lastAnnouncedCount.value
      ) {
        searchWasSubmitted.value = false
        lastAnnouncedCount.value = totalCount.value
        announcementNonce.value++
      }
      if (newFocusIsRequested.value) {
        await nextTick()
        const firstLink = orgResultsContainer.value?.querySelector(
          'a'
        ) as HTMLElement
        firstLink?.focus()
        newFocusIsRequested.value = false
      }
    },
    { flush: 'post' }
  )

  const [, nOrganisations] = await Promise.all([
    asyncData,
    nOrganisationsPromise,
  ])

  const doSearch = (searchtext: string) => {
    const newQuery = { searchtext: searchtext || undefined }
    router.push(localePath({ path: '/organisatie', query: newQuery }))
    newFocusIsRequested.value = true
    searchWasSubmitted.value = true
  }

  return {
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
  }
}
