import { describe, it, expect, vi, beforeEach } from 'vitest'

import { useOrganisatieIndex } from '../../../app/composables/useOrganisatieIndex'

const localeRef = ref('nl')
const routeObj = reactive<{
  query: Record<string, string>
  fullPath: string
}>({
  query: {},
  fullPath: '/organisatie',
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
vi.stubGlobal('watch', () => () => {})
vi.stubGlobal('nextTick', nextTick)
vi.stubGlobal('scroll', vi.fn())

const buildAsyncData = (data: unknown) => ({
  data: ref(data),
  pending: ref(false),
})
const useAsyncDataMock = vi.fn()
vi.stubGlobal('useAsyncData', useAsyncDataMock)

const fetchManyMock = vi.fn()
const getCountOrganisationMock = vi.fn()
vi.mock('@/services/organisation', () => ({
  default: {
    fetchMany: (...args: unknown[]) => fetchManyMock(...args),
    getCountOrganisation: (...args: unknown[]) =>
      getCountOrganisationMock(...args),
  },
}))

describe('useOrganisatieIndex', () => {
  beforeEach(() => {
    routerPush.mockClear()
    localePath.mockClear()
    fetchManyMock.mockClear()
    getCountOrganisationMock.mockClear()
    routeObj.query = {}
    routeObj.fullPath = '/organisatie'
    localeRef.value = 'nl'
  })

  it('exposes data, totalCount, organisations, nPages from useAsyncData', async () => {
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({
        results: [{ name: 'A' }, { name: 'B' }],
        total_count: 30,
      })
    )
    getCountOrganisationMock.mockResolvedValue(42)

    const result = await useOrganisatieIndex()
    expect(result.totalCount.value).toBe(30)
    expect(result.organisations.value).toHaveLength(2)
    expect(result.nPages.value).toBe(3) // ceil(30 / 10) default page length
    expect(result.page.value).toBe('1')
  })

  it('honours query.limit when computing nPages', async () => {
    routeObj.query = { limit: '5' }
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({ results: [], total_count: 12 })
    )
    getCountOrganisationMock.mockResolvedValue(0)

    const result = await useOrganisatieIndex()
    expect(result.nPages.value).toBe(3) // ceil(12 / 5)
  })

  it('setPage pushes router with the new page and scrolls to top', async () => {
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({ results: [], total_count: 0 })
    )
    getCountOrganisationMock.mockResolvedValue(0)

    const result = await useOrganisatieIndex()
    result.setPage(2)
    expect(routerPush).toHaveBeenCalledOnce()
    const call = (routerPush.mock.calls[0]?.[0] ?? {}) as {
      query?: { page?: string }
    }
    expect(call.query?.page).toBe('2')
  })

  it('doSearch pushes router with the new searchtext (path /organisatie)', async () => {
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({ results: [], total_count: 0 })
    )
    getCountOrganisationMock.mockResolvedValue(0)

    const result = await useOrganisatieIndex()
    result.doSearch('Gemeente Y')

    expect(routerPush).toHaveBeenCalledOnce()
    const call = (routerPush.mock.calls[0]?.[0] ?? {}) as {
      query?: { searchtext?: string }
      path?: string
    }
    expect(call.query?.searchtext).toBe('Gemeente Y')
    expect(call.path).toBe('/organisatie')
  })

  it('doSearch with an empty string clears the searchtext', async () => {
    useAsyncDataMock.mockReturnValue(
      buildAsyncData({ results: [], total_count: 0 })
    )
    getCountOrganisationMock.mockResolvedValue(0)

    const result = await useOrganisatieIndex()
    result.doSearch('')

    const call = (routerPush.mock.calls[0]?.[0] ?? {}) as {
      query?: { searchtext?: string }
    }
    expect(call.query?.searchtext).toBeUndefined()
  })
})
