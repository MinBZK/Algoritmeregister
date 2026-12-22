import { describe, it, expect, vi, beforeEach } from 'vitest'

const useFetchMock = vi.fn().mockResolvedValue({ data: { value: null } })
const fetchMock = vi.fn().mockResolvedValue({})
const runtimeConfigMock = vi.fn(() => ({
  public: { apiBaseUrl: 'http://api.test' },
}))

vi.stubGlobal('useFetch', useFetchMock)
vi.stubGlobal('$fetch', fetchMock)
vi.stubGlobal('useRuntimeConfig', runtimeConfigMock)

const organisationService = (await import('../../../services/organisation'))
  .default

beforeEach(() => {
  useFetchMock.mockClear()
  fetchMock.mockClear()
})

describe('organisation service (Nuxt)', () => {
  it('getOne → useFetch /organisation-details/{id}/{lang}', () => {
    organisationService.getOne('gm0001', 'NLD' as never)
    expect(useFetchMock).toHaveBeenCalledWith(
      '/organisation-details/gm0001/NLD',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('fetchMany → POST /organisation/{lang} via $fetch with sanitized body', () => {
    organisationService.fetchMany(
      { page: '1', searchtext: '' } as never,
      'NLD' as never
    )
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/NLD',
      expect.objectContaining({
        method: 'POST',
        body: { page: '1' }, // empty searchtext stripped
        baseURL: 'http://api.test',
      })
    )
  })

  it('fetchMany → keeps a non-empty searchtext in the body', () => {
    // The other branch of the sanitizer: searchtext present → must NOT be stripped
    organisationService.fetchMany(
      { page: '1', searchtext: 'amir' } as never,
      'NLD' as never
    )
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/NLD',
      expect.objectContaining({
        body: { page: '1', searchtext: 'amir' },
      })
    )
  })

  it('getFullNameOrganisation → GET /organisation/{lang}/{search}', () => {
    organisationService.getFullNameOrganisation('foo', 'NLD' as never)
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/NLD/foo',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('getCountOrganisation → GET /organisation-count/{lang}', () => {
    organisationService.getCountOrganisation('NLD' as never)
    expect(useFetchMock).toHaveBeenCalledWith(
      '/organisation-count/NLD',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('getOrgIdByCode → $fetch /organisation/{code}', async () => {
    await organisationService.getOrgIdByCode('GMX')
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/GMX',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('getOrgRelationById → useFetch /organisation-relation/{id}', () => {
    organisationService.getOrgRelationById('gm0001')
    expect(useFetchMock).toHaveBeenCalledWith(
      '/organisation-relation/gm0001',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('fetchOrgChildrenById → $fetch /organisation-child-relation/{lang}/{id}', () => {
    organisationService.fetchOrgChildrenById('NLD' as never, 'gm0001')
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation-child-relation/NLD/gm0001',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })
})
