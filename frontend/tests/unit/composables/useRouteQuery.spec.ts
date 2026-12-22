import { describe, it, expect, vi } from 'vitest'

import { useRouteQuery } from '../../../app/composables/useRouteQuery'

// Nuxt auto-imports `useRoute` and `reactive` at runtime; stub them as globals
// before the composable module is loaded. The composable then resolves them
// against the stubs at call time.
const useRouteMock = vi.fn()
vi.stubGlobal('useRoute', useRouteMock)
vi.stubGlobal('reactive', reactive)

describe('useRouteQuery', () => {
  it('returns an empty reactive object when the route has no `q` param', () => {
    useRouteMock.mockReturnValue({ query: {} })
    const parsed = useRouteQuery()
    expect(parsed).toEqual({})
  })

  it('parses a qs-encoded `q` string into a reactive object', () => {
    useRouteMock.mockReturnValue({
      query: { q: 'page=2&filter[type]=gemeente' },
    })
    const parsed = useRouteQuery() as Record<string, unknown>
    expect(parsed.page).toBe('2')
    expect(parsed.filter).toEqual({ type: 'gemeente' })
  })

  it('uses the first element when `q` is an array (Nuxt sometimes returns string[])', () => {
    useRouteMock.mockReturnValue({
      query: { q: ['page=2', 'page=99'] },
    })
    const parsed = useRouteQuery() as Record<string, unknown>
    expect(parsed.page).toBe('2')
  })

  it('treats an undefined `q` as an empty string', () => {
    useRouteMock.mockReturnValue({ query: { q: undefined } })
    const parsed = useRouteQuery()
    expect(parsed).toEqual({})
  })
})
