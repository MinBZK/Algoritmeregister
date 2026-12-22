import { describe, it, expect, vi, beforeEach } from 'vitest'

import type { AkPageTreeNode } from '../../../services/algoritmekader'

// Pinia-free useState replacement that just returns a Vue ref per key --
// same pattern as useOrganisation.spec.ts.
const stateStore = new Map<string, ReturnType<typeof ref>>()
const useStateMock = vi.fn(<T>(key: string, init: () => T) => {
  if (!stateStore.has(key)) stateStore.set(key, ref(init()))
  return stateStore.get(key)!
})

const getNavigationMock = vi.fn()
vi.mock('@/services/algoritmekader', () => ({
  default: { getNavigation: getNavigationMock },
}))

vi.stubGlobal('useState', useStateMock)

const routeMock = { path: '/nl/algoritmekader' }
vi.stubGlobal('useRoute', () => routeMock)
vi.stubGlobal('computed', computed)

const { useAkNavigation, useAkPath } =
  await import('../../../app/composables/useAkNavigation')

const node = (overrides: Partial<AkPageTreeNode>): AkPageTreeNode => ({
  id: 0,
  parent_id: null,
  page_type: 'PAGE',
  slug: '',
  path: '',
  position: 0,
  depth: 1,
  in_navigation: true,
  hide_path: false,
  title: '',
  summary: null,
  is_published: true,
  ...overrides,
})

beforeEach(() => {
  stateStore.clear()
  getNavigationMock.mockReset()
})

describe('useAkNavigation', () => {
  it('starts empty', () => {
    const { navigation } = useAkNavigation()
    expect(navigation.value).toEqual([])
  })

  it('ensureLoaded fetches and keeps only published pages', async () => {
    getNavigationMock.mockResolvedValue({
      data: {
        value: [
          node({ id: 1, path: '/a', is_published: true }),
          node({ id: 2, path: '/b', is_published: false }),
        ],
      },
    })

    const { navigation, ensureLoaded } = useAkNavigation()
    await ensureLoaded()

    expect(navigation.value).toHaveLength(1)
    expect(navigation.value[0]?.path).toBe('/a')
  })

  it('ensureLoaded is a no-op once already populated (dedupe)', async () => {
    getNavigationMock.mockResolvedValue({
      data: { value: [node({ id: 1, path: '/a' })] },
    })

    const { ensureLoaded } = useAkNavigation()
    await ensureLoaded()
    await ensureLoaded()

    expect(getNavigationMock).toHaveBeenCalledTimes(1)
  })

  it('ensureLoaded falls back to an empty list when the fetch returns nothing', async () => {
    getNavigationMock.mockResolvedValue({ data: { value: null } })

    const { navigation, ensureLoaded } = useAkNavigation()
    await ensureLoaded()

    expect(navigation.value).toEqual([])
  })
})

describe('useAkPath', () => {
  // Derived from route.path because route.params.path only exists on the
  // [...path].vue catch-all -- a static sibling route read it as empty and
  // every consumer concluded it was on the section landing page.
  it.each([
    ['/nl/algoritmekader', '/index'],
    ['/nl/algoritmekader/', '/index'],
    ['/nl/algoritmekader/woordenlijst', '/woordenlijst'],
    ['/nl/algoritmekader/onderwerpen/data', '/onderwerpen/data'],
  ])('%s → %s', (path, expected) => {
    routeMock.path = path
    expect(useAkPath().value).toBe(expected)
  })
})
