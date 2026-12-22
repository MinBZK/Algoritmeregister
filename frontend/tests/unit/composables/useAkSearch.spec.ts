import { describe, it, expect, vi, beforeEach } from 'vitest'

import { useAkSearch } from '../../../app/composables/useAkSearch'

const routeObj = reactive<{ query: Record<string, string> }>({ query: {} })
const routerPush = vi.fn()
const localePath = vi.fn((to: unknown) => to)
const t = vi.fn((key: string, n?: number) => `${key}:${n ?? ''}`)

vi.stubGlobal('useI18n', () => ({ t }))
vi.stubGlobal('useRouter', () => ({ push: routerPush }))
vi.stubGlobal('useRoute', () => routeObj)
vi.stubGlobal('useLocalePath', () => localePath)
vi.stubGlobal('ref', ref)
vi.stubGlobal('computed', computed)
vi.stubGlobal('nextTick', nextTick)
vi.stubGlobal('scroll', vi.fn())

const watchCallbacks: Array<(v: unknown) => void | Promise<void>> = []
vi.stubGlobal('watch', (_src: unknown, cb: (v: unknown) => void) => {
  watchCallbacks.push(cb)
  return () => {}
})
const onMountedCallbacks: Array<() => void> = []
vi.stubGlobal('onMounted', (cb: () => void) => {
  onMountedCallbacks.push(cb)
})

const useAsyncDataMock = vi.fn()
vi.stubGlobal('useAsyncData', useAsyncDataMock)

const searchMock = vi.fn()
vi.mock('@/services/algoritmekader', () => ({
  default: { search: (...args: unknown[]) => searchMock(...args) },
}))

const result = (n: number) => ({
  title: `Pagina ${n}`,
  path: `/nl/algoritmekader/p${n}`,
  url: `/nl/algoritmekader/p${n}`,
  page_type: 'PAGE',
  source_type: 'ak_page',
  section: null,
  snippet: [],
  extra_matches: 0,
})

const withResults = (count: number) =>
  useAsyncDataMock.mockReturnValue({
    data: ref({
      results: Array.from({ length: count }, (_, i) => result(i + 1)),
      semantic: true,
    }),
    pending: ref(false),
  })

const fetcher = () =>
  useAsyncDataMock.mock.lastCall?.[1] as () => Promise<unknown>

describe('useAkSearch', () => {
  beforeEach(() => {
    routerPush.mockClear()
    searchMock.mockReset()
    useAsyncDataMock.mockReset()
    watchCallbacks.length = 0
    onMountedCallbacks.length = 0
    routeObj.query = {}
  })

  it('pages the ranked results ten at a time', async () => {
    routeObj.query = { q: 'bias', page: '2' }
    withResults(23)

    const search = await useAkSearch()

    expect(search.totalCount.value).toBe(23)
    expect(search.nPages.value).toBe(3)
    expect(search.pageResults.value.map((r) => r.title)).toEqual(
      Array.from({ length: 10 }, (_, i) => `Pagina ${i + 11}`)
    )
  })

  it('searches the trimmed query', async () => {
    routeObj.query = { q: '  iama ' }
    withResults(0)
    searchMock.mockResolvedValue({ results: [], semantic: false })

    await useAkSearch()
    await fetcher()()

    expect(searchMock).toHaveBeenCalledWith('iama')
  })

  it('does not call the API for a query shorter than two characters', async () => {
    routeObj.query = { q: 'a' }
    withResults(0)

    await useAkSearch()
    const response = await fetcher()()

    expect(searchMock).not.toHaveBeenCalled()
    expect(response).toEqual({ results: [], semantic: false })
  })

  it('falls back to page 1 for an invalid page', async () => {
    routeObj.query = { q: 'bias', page: 'abc' }
    withResults(5)

    const search = await useAkSearch()

    expect(search.page.value).toBe(1)
  })

  it('setPage keeps the query and pushes the new page', async () => {
    routeObj.query = { q: 'bias' }
    withResults(15)

    const search = await useAkSearch()
    search.setPage(2)

    expect(routerPush).toHaveBeenCalledWith({
      query: { q: 'bias', page: '2' },
    })
  })

  it('announces the count once a new search has loaded', async () => {
    routeObj.query = { q: 'bias' }
    withResults(3)

    const search = await useAkSearch()
    const [onQueryChange, onLoadingChange] = watchCallbacks

    expect(search.resultAnnouncement.value).toBe('')
    await onLoadingChange?.(false)
    expect(search.resultAnnouncement.value).toBe('')

    await onQueryChange?.('nieuw')
    await onLoadingChange?.(false)
    expect(search.resultAnnouncement.value).toBe('akSearch.foundResults:3')
  })

  it('requests focus and an announcement when arriving with a query', async () => {
    vi.useFakeTimers()
    routeObj.query = { q: 'bias' }
    withResults(2)

    const search = await useAkSearch()
    onMountedCallbacks.forEach((cb) => cb())
    vi.advanceTimersByTime(300)

    expect(search.newFocusIsRequested.value).toBe(true)
    expect(search.resultAnnouncement.value).toBe('akSearch.foundResults:2')
    vi.useRealTimers()
  })
})
