import { describe, it, expect, vi, beforeEach } from 'vitest'

const useFetchMock = vi.fn().mockResolvedValue({ data: { value: null } })
const runtimeConfigMock = vi.fn(() => ({
  public: { apiBaseUrl: 'http://api.test' },
}))

const fetchMock = vi.fn().mockResolvedValue([])
vi.stubGlobal('useFetch', useFetchMock)
vi.stubGlobal('$fetch', fetchMock)
vi.stubGlobal('useRuntimeConfig', runtimeConfigMock)

const algoritmekaderService = (await import('../../../services/algoritmekader'))
  .default

beforeEach(() => {
  useFetchMock.mockClear()
  fetchMock.mockClear()
})

describe('algoritmekader service (Nuxt)', () => {
  it('getNavigation → useFetch /algoritmekader/navigation', () => {
    algoritmekaderService.getNavigation()
    expect(useFetchMock).toHaveBeenCalledWith(
      '/algoritmekader/navigation',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('getGlossary → useFetch /algoritmekader/glossary', () => {
    algoritmekaderService.getGlossary()
    expect(useFetchMock).toHaveBeenCalledWith(
      '/algoritmekader/glossary',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })

  it('getPage → useFetch /algoritmekader/page{path}', () => {
    algoritmekaderService.getPage('/onderwerpen/data')
    expect(useFetchMock).toHaveBeenCalledWith(
      '/algoritmekader/page/onderwerpen/data',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
    expect(useFetchMock.mock.lastCall?.[1]).not.toHaveProperty('query')
  })

  it('getPage with a preview token → passes it and keys the fetch apart', () => {
    algoritmekaderService.getPage('/onderwerpen/data', 'abc')
    expect(useFetchMock).toHaveBeenCalledWith(
      '/algoritmekader/page/onderwerpen/data',
      expect.objectContaining({
        query: { voorbeeld: 'abc' },
        key: 'ak-page/onderwerpen/data?voorbeeld=abc',
      })
    )
  })

  it('search → $fetch /algoritmekader/search with q', () => {
    algoritmekaderService.search('iama')
    expect(fetchMock).toHaveBeenCalledWith('/algoritmekader/search', {
      baseURL: 'http://api.test',
      query: { q: 'iama' },
    })
  })

  it('getSearchSuggestions → $fetch /algoritmekader/search/suggestions with q', () => {
    algoritmekaderService.getSearchSuggestions('iam')
    expect(fetchMock).toHaveBeenCalledWith(
      '/algoritmekader/search/suggestions',
      { baseURL: 'http://api.test', query: { q: 'iam' } }
    )
  })
})
