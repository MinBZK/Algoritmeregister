// Specs for the single-purpose Nuxt service files: brokenlink, textLoader, templates.
import { describe, it, expect, vi, beforeEach } from 'vitest'

import brokenlinkService from '../../../services/brokenlink'
import { getAllContent } from '../../../services/textLoader'
import templatesService from '../../../services/templates'

const useFetchMock = vi.fn().mockResolvedValue({ data: { value: null } })
const fetchMock = vi.fn().mockResolvedValue({})
const runtimeConfigMock = vi.fn(() => ({
  public: { apiBaseUrl: 'http://api.test' },
}))
const nuxtAppMock = vi.fn(() => ({
  payload: { data: {} },
  static: { data: {} },
}))
// getAllContent() asks the current route which content groups it needs, so
// each test sets the route name it is standing on.
let routeName = 'index___nl'
const useRouteMock = vi.fn(() => ({ name: routeName }))

vi.stubGlobal('useFetch', useFetchMock)
vi.stubGlobal('$fetch', fetchMock)
vi.stubGlobal('useRuntimeConfig', runtimeConfigMock)
vi.stubGlobal('useNuxtApp', nuxtAppMock)
vi.stubGlobal('useRoute', useRouteMock)

beforeEach(() => {
  useFetchMock.mockClear()
  fetchMock.mockClear()
  routeName = 'index___nl'
})

describe('brokenlink service (Nuxt)', () => {
  it('getBrokenLinks → useFetch /broken-links/{lang}', () => {
    brokenlinkService.getBrokenLinks('NLD' as never)
    expect(useFetchMock).toHaveBeenCalledWith(
      '/broken-links/NLD',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })
})

describe('textLoader service', () => {
  it('getAllContent → useFetch /static-content with dedupe + cache key', () => {
    getAllContent()
    expect(useFetchMock).toHaveBeenCalledWith(
      '/static-content',
      expect.objectContaining({
        method: 'GET',
        key: 'supporting-text-index',
        dedupe: 'defer',
        baseURL: 'http://api.test',
      })
    )
    // The transform option is a real function that the test confirms exists.
    const opts = useFetchMock.mock.calls[0]?.[1] as { transform?: unknown }
    expect(typeof opts?.transform).toBe('function')
  })

  it('fetches only the groups the current page reads, plus shared ones', () => {
    getAllContent()
    const opts = useFetchMock.mock.calls[0]?.[1] as {
      query?: { groups?: string[] }
    }
    expect(opts?.query?.groups).toEqual(['Home', 'Zoekbalk'])
  })

  it('a page-only group ships only on the page that renders it', () => {
    routeName = 'footer-release-notes___nl'
    getAllContent()
    const opts = useFetchMock.mock.calls[0]?.[1] as {
      key?: string
      query?: { groups?: string[] }
    }
    expect(opts?.query?.groups).toEqual(['Footer: Release-notes', 'Zoekbalk'])
    // Keyed per route so it does not share a payload entry with other pages.
    expect(opts?.key).toBe('supporting-text-footer-release-notes')
  })

  it('falls back to the full tree on a route it does not know', () => {
    routeName = 'some-new-page___nl'
    getAllContent()
    const opts = useFetchMock.mock.calls[0]?.[1] as {
      key?: string
      query?: unknown
    }
    // No groups filter at all: an unmapped page must never render raw keys.
    expect(opts?.query).toBeUndefined()
    expect(opts?.key).toBe('supporting-text-all')
  })
})

describe('templates service (Nuxt)', () => {
  it('getAllTemplates → $fetch templates/1.0/{lang}', () => {
    templatesService.getAllTemplates('NLD' as never)
    expect(fetchMock).toHaveBeenCalledWith(
      'templates/1.0/NLD',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getTemplate → useFetch templates/1.0/{lang}/{id}', () => {
    templatesService.getTemplate('NLD' as never, 't-1')
    expect(useFetchMock).toHaveBeenCalledWith(
      'templates/1.0/NLD/t-1',
      expect.objectContaining({ baseURL: 'http://api.test' })
    )
  })
})
