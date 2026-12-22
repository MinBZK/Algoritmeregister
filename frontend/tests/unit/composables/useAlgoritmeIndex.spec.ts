import { describe, it, expect, vi, beforeEach } from 'vitest'

import { useAlgoritmeIndex } from '../../../app/composables/useAlgoritmeIndex'

// --- Nuxt + Vue global stubs ---------------------------------------------

const localeRef = ref('nl')
const routeObj = reactive<{ query: Record<string, string>; fullPath: string }>({
  query: {},
  fullPath: '/algoritme',
})
const routerPush = vi.fn()
const localePath = vi.fn((to: unknown) => to)

const t = vi.fn(
  (key: string, params?: Record<string, unknown>) => `${key}:${params?.n ?? ''}`
)
vi.stubGlobal('useI18n', () => ({ locale: localeRef, t }))
vi.stubGlobal('useRouter', () => ({ push: routerPush }))
vi.stubGlobal('useRoute', () => routeObj)
vi.stubGlobal('useLocalePath', () => localePath)
vi.stubGlobal('ref', ref)
vi.stubGlobal('computed', computed)
// The composable's `watch(loading, ...)` drives focus + live-region side effects.
// Real `watch` outside a component setup leaks effects that hang the test runner,
// so capture the callback instead and invoke it manually to simulate a fetch
// completing. Returns a stop fn, as the real `watch` does.
const watchCallbacks: Array<(v: boolean) => void | Promise<void>> = []
vi.stubGlobal('watch', (_src: unknown, cb: (v: boolean) => void) => {
  watchCallbacks.push(cb)
  return () => {}
})
vi.stubGlobal('nextTick', nextTick)
vi.stubGlobal('scroll', vi.fn())

// onMounted: capture the callback for manual invocation.
const onMountedCallbacks: Array<() => void> = []
vi.stubGlobal('onMounted', (cb: () => void) => {
  onMountedCallbacks.push(cb)
})

// useAsyncData: plain object with data + pending refs. NOT a thenable — when
// the composable does `await asyncData`, JS resolves a non-thenable value to
// itself synchronously, so execution continues. A thenable mock would
// trigger Promise-resolution recursion and hang the test runner.
const buildAsyncData = (data: unknown) => ({
  data: ref(data),
  pending: ref(false),
})
const useAsyncDataMock = vi.fn()
vi.stubGlobal('useAsyncData', useAsyncDataMock)

// --- Service + util mocks ------------------------------------------------

const fetchAllMock = vi.fn()
const getFullNameOrganisationMock = vi.fn()
vi.mock('@/services/algoritme', () => ({
  default: { fetchAll: (...args: unknown[]) => fetchAllMock(...args) },
}))
vi.mock('@/services/organisation', () => ({
  default: {
    getFullNameOrganisation: (...args: unknown[]) =>
      getFullNameOrganisationMock(...args),
  },
}))

// --- Tests ----------------------------------------------------------------

describe('useAlgoritmeIndex', () => {
  beforeEach(() => {
    routerPush.mockClear()
    localePath.mockClear()
    fetchAllMock.mockClear()
    getFullNameOrganisationMock.mockClear()
    onMountedCallbacks.length = 0
    watchCallbacks.length = 0
    routeObj.query = {}
    routeObj.fullPath = '/algoritme'
    localeRef.value = 'nl'
  })

  it('exposes data, loading, page, totalCount, algoritmes, nPages from useAsyncData', async () => {
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({
        results: [{ lars: 'l-1' }, { lars: 'l-2' }],
        total_count: 25,
      })
    )

    const result = await useAlgoritmeIndex()
    expect(result.totalCount.value).toBe(25)
    expect(result.algoritmes.value).toHaveLength(2)
    expect(result.page.value).toBe('1') // default when query.page is missing
    expect(result.nPages.value).toBe(3) // ceil(25 / 10)
  })

  it('uses the query.page when present', async () => {
    routeObj.query = { page: '4' }
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({ results: [], total_count: 0 })
    )

    const result = await useAlgoritmeIndex()
    expect(result.page.value).toBe('4')
  })

  it('setPage pushes the router with the new page query', async () => {
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({ results: [], total_count: 0 })
    )

    const result = await useAlgoritmeIndex()
    result.setPage(3)
    expect(routerPush).toHaveBeenCalledOnce()
    const call = (routerPush.mock.calls[0]?.[0] ?? {}) as {
      query?: { page?: string }
    }
    expect(call.query?.page).toBe('3')
  })

  it('doSearch with an organisation match swaps searchtext for organisation', async () => {
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({ results: [], total_count: 0 })
    )
    getFullNameOrganisationMock.mockResolvedValue({
      organisations: [{ name: 'Gemeente X', org_id: 'gemeente-x' }],
    })

    const result = await useAlgoritmeIndex()
    await result.doSearch('Gemeente X')

    expect(getFullNameOrganisationMock).toHaveBeenCalledWith(
      'Gemeente X',
      'NLD'
    )
    expect(routerPush).toHaveBeenCalledOnce()
    const call = (routerPush.mock.calls[0]?.[0] ?? {}) as {
      query?: { organisation?: string; searchtext?: string }
    }
    expect(call.query?.organisation).toBe('gemeente-x')
    expect(call.query?.searchtext).toBeUndefined()
  })

  it('doSearch with no organisation match keeps the search as freetext', async () => {
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({ results: [], total_count: 0 })
    )
    getFullNameOrganisationMock.mockResolvedValue(null)

    const result = await useAlgoritmeIndex()
    await result.doSearch('keyword')

    const call = (routerPush.mock.calls[0]?.[0] ?? {}) as {
      query?: { searchtext?: string; page?: string }
    }
    expect(call.query?.searchtext).toBe('keyword')
    expect(call.query?.page).toBe('1')
  })

  // Empty searchbox + Enter must NOT hit /organisation/{lang}/, which 307s and
  // surfaces as an unhandled FetchError in the browser console.
  it('doSearch with empty string skips the organisation lookup and clears searchtext', async () => {
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({ results: [], total_count: 0 })
    )

    const result = await useAlgoritmeIndex()
    await result.doSearch('')

    expect(getFullNameOrganisationMock).not.toHaveBeenCalled()
    expect(routerPush).toHaveBeenCalledOnce()
    const call = (routerPush.mock.calls[0]?.[0] ?? {}) as {
      query?: { searchtext?: string; organisation?: string; page?: string }
    }
    expect(call.query?.searchtext).toBeUndefined()
    expect(call.query?.page).toBe('1')
  })

  it('onMounted triggers focus + live-region announcement when arriving with searchtext', async () => {
    routeObj.query = { searchtext: 'foo' }
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({ results: [], total_count: 0 })
    )

    vi.useFakeTimers()
    const result = await useAlgoritmeIndex()
    expect(onMountedCallbacks).toHaveLength(1)
    onMountedCallbacks[0]?.()

    expect(result.newFocusIsRequested.value).toBe(true)
    // Empty until the delayed announcement fires, so the count the <h1> already
    // carries is not read out a second time on load.
    expect(result.resultAnnouncement.value).toBe('')
    vi.advanceTimersByTime(300)
    expect(result.resultAnnouncement.value).toContain('foundResults')
    vi.useRealTimers()
  })

  it('stays silent when a refetch leaves the result count unchanged (pagination)', async () => {
    const asyncData = buildAsyncData({ results: [], total_count: 25 })
    useAsyncDataMock.mockReturnValue(asyncData)

    const result = await useAlgoritmeIndex()
    // Simulate paging: a fetch completes but the total is the same.
    await watchCallbacks[0]?.(false)

    // Re-announcing "25 resultaten gevonden" here would imply a new search ran.
    expect(result.resultAnnouncement.value).toBe('')
  })

  it('announces when a refetch changes the result count (filter change)', async () => {
    const asyncData = buildAsyncData({ results: [], total_count: 25 })
    useAsyncDataMock.mockReturnValue(asyncData)

    const result = await useAlgoritmeIndex()
    asyncData.data.value = { results: [], total_count: 4 }
    await watchCallbacks[0]?.(false)

    expect(result.resultAnnouncement.value).toContain('foundResults')
  })

  it('announces a submitted search even when the count is unchanged', async () => {
    const asyncData = buildAsyncData({ results: [], total_count: 25 })
    useAsyncDataMock.mockReturnValue(asyncData)
    getFullNameOrganisationMock.mockResolvedValue(null)

    const result = await useAlgoritmeIndex()
    await result.doSearch('foo')
    await watchCallbacks[0]?.(false)

    // Same total as before, but the user submitted a search — must be announced.
    expect(result.resultAnnouncement.value).toContain('foundResults')
  })

  it('onMounted no-ops when arriving without searchtext or organisation', async () => {
    routeObj.query = {}
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({ results: [], total_count: 0 })
    )

    const result = await useAlgoritmeIndex()
    onMountedCallbacks[0]?.()

    expect(result.newFocusIsRequested.value).toBe(false)
    expect(result.resultAnnouncement.value).toBe('')
  })
})
