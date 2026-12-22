import { describe, it, expect, vi, beforeEach } from 'vitest'

import algoritmeService, { selectionBody } from '../../../services/algoritme'

// Stub Nuxt auto-imported globals. Service files reference these as free vars
// (resolved at call time), so the stubs only need to be present when service
// functions execute, not at import time.
const useFetchMock = vi.fn().mockResolvedValue({ data: { value: null } })
const fetchMock = vi.fn().mockResolvedValue({})
const runtimeConfigMock = vi.fn(() => ({
  public: {
    apiBaseUrl: 'http://api.test',
    aanleverBaseUrl: 'http://aanlever.test',
  },
}))

vi.stubGlobal('useFetch', useFetchMock)
vi.stubGlobal('$fetch', fetchMock)
vi.stubGlobal('useRuntimeConfig', runtimeConfigMock)

beforeEach(() => {
  useFetchMock.mockClear()
  fetchMock.mockClear()
})

describe('algoritme service', () => {
  it('getAll → POST /algoritme/{lang} via useFetch with sanitized body', () => {
    algoritmeService.getAll(
      { page: '1', searchtext: '' } as never,
      'NLD' as never
    )
    expect(useFetchMock).toHaveBeenCalledWith(
      '/algoritme/NLD',
      expect.objectContaining({
        method: 'POST',
        body: { page: '1' }, // empty searchtext stripped
        baseURL: 'http://api.test',
      })
    )
  })

  it('fetchAll → POST /algoritme/{lang} via $fetch with sanitized body', () => {
    algoritmeService.fetchAll(
      { page: '2', searchtext: 'foo' } as never,
      'NLD' as never
    )
    expect(fetchMock).toHaveBeenCalledWith(
      '/algoritme/NLD',
      expect.objectContaining({
        method: 'POST',
        body: { page: '2', searchtext: 'foo' },
        baseURL: 'http://api.test',
      })
    )
  })

  it('getOne → GET /algoritme/{lang}/{id}', () => {
    algoritmeService.getOne('l-1', 'NLD' as never)
    expect(useFetchMock).toHaveBeenCalledWith(
      '/algoritme/NLD/l-1',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('getCount → GET /db-count/{column}', () => {
    algoritmeService.getCount('name')
    expect(useFetchMock).toHaveBeenCalledWith(
      '/db-count/name',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('getTotalCount → GET /algoritme/total-count', () => {
    algoritmeService.getTotalCount()
    expect(useFetchMock).toHaveBeenCalledWith(
      '/algoritme/total-count',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('getHighlighted → GET /precomputed/{lang}', () => {
    algoritmeService.getHighlighted('NLD' as never)
    expect(useFetchMock).toHaveBeenCalledWith(
      '/precomputed/NLD',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('getColumns → GET /columns/', () => {
    algoritmeService.getColumns()
    expect(useFetchMock).toHaveBeenCalledWith(
      '/columns/',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('getCountWithFilledColumns → GET /completeness/ with columns query', () => {
    algoritmeService.getCountWithFilledColumns(['a', 'b'])
    expect(useFetchMock).toHaveBeenCalledWith(
      '/completeness/',
      expect.objectContaining({ query: { columns: ['a', 'b'] } })
    )
  })

  it('getApiStandard → GET /v{version}/openapi.json against aanleverBaseUrl', () => {
    algoritmeService.getApiStandard('0.4')
    expect(useFetchMock).toHaveBeenCalledWith(
      '/v0_4/openapi.json',
      expect.objectContaining({ baseURL: 'http://aanlever.test' })
    )
  })

  describe('downloadXxxUrl helpers (pure string builders)', () => {
    it('downloadAllUrl', () => {
      expect(algoritmeService.downloadAllUrl('NLD' as never)).toBe(
        'http://api.test/downloads/NLD'
      )
    })

    it('downloadAllPublishedVersionsUrl', () => {
      expect(
        algoritmeService.downloadAllPublishedVersionsUrl('NLD' as never)
      ).toBe('http://api.test/downloads/history/NLD')
    })

    it('downloadOneUrl', () => {
      expect(algoritmeService.downloadOneUrl('l-1', 'NLD' as never)).toBe(
        'http://api.test/downloads/algorithms/l-1/NLD'
      )
    })

    it('downloadAllPublishedVersionsOneUrl', () => {
      expect(
        algoritmeService.downloadAllPublishedVersionsOneUrl(
          'l-1',
          'NLD' as never
        )
      ).toBe('http://api.test/downloads/history/algorithms/l-1/NLD')
    })
  })

  it('getSearchSuggestion → GET /suggestion/{lang}/{search}', () => {
    algoritmeService.getSearchSuggestion('foo', 'NLD' as never)
    expect(fetchMock).toHaveBeenCalledWith(
      '/suggestion/NLD/foo',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('getSimilar → GET /algoritme/{lang}/similar/{lars}', () => {
    algoritmeService.getSimilar('l-1', 'NLD' as never)
    expect(useFetchMock).toHaveBeenCalledWith(
      '/algoritme/NLD/similar/l-1',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })
})

describe('selectionBody', () => {
  it('keeps the search and filters but drops paging and sorting', () => {
    expect(
      selectionBody({
        page: '3',
        limit: '10',
        sort_option: 'name',
        searchtext: 'chatbot',
        organisationtype: 'gemeente',
      })
    ).toEqual({ searchtext: 'chatbot', organisationtype: 'gemeente' })
  })

  it('drops an empty search text like the search itself does', () => {
    expect(selectionBody({ searchtext: '', status: 'in_gebruik' })).toEqual({
      status: 'in_gebruik',
    })
  })
})
