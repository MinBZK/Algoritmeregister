import algoritmekaderService from '@/services/algoritmekader'
import type { AkSearchResponse } from '@/services/algoritmekader'

export const AK_SEARCH_PAGE_LENGTH = 10

const EMPTY: AkSearchResponse = { results: [], semantic: false }

export const useAkSearch = async () => {
  const { t } = useI18n()
  const router = useRouter()
  const localePath = useLocalePath()
  const route = useRoute()

  const q = computed(() => String(route.query.q ?? '').trim())
  const page = computed(() => Math.max(1, Number(route.query.page) || 1))

  const asyncData = useAsyncData(
    () => `ak-search-${q.value}`,
    () =>
      q.value.length >= 2
        ? algoritmekaderService.search(q.value)
        : Promise.resolve(EMPTY)
  )
  const { data, pending } = asyncData

  const loading = computed(() => pending.value)
  const results = computed(() => data.value?.results ?? [])
  const totalCount = computed(() => results.value.length)
  const nPages = computed(() =>
    Math.ceil(totalCount.value / AK_SEARCH_PAGE_LENGTH)
  )
  const pageResults = computed(() =>
    results.value.slice(
      (page.value - 1) * AK_SEARCH_PAGE_LENGTH,
      page.value * AK_SEARCH_PAGE_LENGTH
    )
  )

  const setPage = (newPage: number) => {
    router.push(
      localePath({ query: { ...route.query, page: newPage.toString() } })
    )
    scroll(0, 0)
  }

  const announcementNonce = ref(0)
  const resultAnnouncement = computed(() => {
    if (announcementNonce.value === 0) return ''
    const alternatingSuffix = announcementNonce.value % 2 === 0 ? ' ' : ''
    return t('akSearch.foundResults', totalCount.value) + alternatingSuffix
  })
  const newFocusIsRequested = ref(false)
  const searchWasSubmitted = ref(false)
  const resultsRef = ref<HTMLElement | null>(null)

  watch(q, () => {
    searchWasSubmitted.value = true
  })

  watch(
    loading,
    async (isLoading) => {
      if (isLoading || !searchWasSubmitted.value) return
      searchWasSubmitted.value = false
      announcementNonce.value++
      await nextTick()
      resultsRef.value?.querySelector<HTMLElement>('a.result--title')?.focus()
    },
    { flush: 'post' }
  )

  onMounted(() => {
    if (q.value) {
      newFocusIsRequested.value = true
      setTimeout(() => announcementNonce.value++, 300)
    }
  })

  await asyncData

  return {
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
  }
}
