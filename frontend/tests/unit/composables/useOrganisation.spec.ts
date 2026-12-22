import { describe, it, expect, vi } from 'vitest'

import { useOrganisation } from '../../../app/composables/useOrganisation'

// Pinia-free useState replacement that just returns a Vue ref per key.
const stateStore = new Map<string, ReturnType<typeof ref>>()
const useStateMock = vi.fn(<T>(key: string, init: () => T) => {
  if (!stateStore.has(key)) stateStore.set(key, ref(init()))
  return stateStore.get(key)!
})

// Single reactive route object — mutating .name triggers the composable's
// watcher because Vue tracks property access through the proxy.
const routeObj = reactive<{ name: string | null }>({
  name: 'organisatie-orgCode-orgId',
})
const useRouteMock = vi.fn(() => routeObj)

vi.stubGlobal('useState', useStateMock)
vi.stubGlobal('useRoute', useRouteMock)
vi.stubGlobal('watch', watch)

describe('useOrganisation', () => {
  it('initialises organisation to null', () => {
    stateStore.clear()
    routeObj.name = 'organisatie-orgCode-orgId'
    const { organisation } = useOrganisation()
    expect(organisation.value).toBeNull()
  })

  it('setOrganisation updates the state ref', () => {
    stateStore.clear()
    const { organisation, setOrganisation } = useOrganisation()
    const page = {
      contact_info: 'x',
      about: 'y',
      name: 'Org',
      show_page: true,
      algoritme_versions: [],
    }
    setOrganisation(page as never)
    expect(organisation.value).toEqual(page)
  })

  it('clears the organisation when the route changes off the organisation-detail page', async () => {
    stateStore.clear()
    routeObj.name = 'organisatie-orgCode-orgId'
    const { organisation, setOrganisation } = useOrganisation()
    setOrganisation({ name: 'Org' } as never)
    expect(organisation.value?.name).toBe('Org')

    // Navigate to an unrelated route — the internal watcher should null it.
    routeObj.name = 'algoritme-index'
    await nextTick()
    expect(organisation.value).toBeNull()
  })

  it('keeps the organisation when the route stays on the detail page', async () => {
    stateStore.clear()
    routeObj.name = 'organisatie-orgCode-orgId'
    const { organisation, setOrganisation } = useOrganisation()
    setOrganisation({ name: 'Org' } as never)

    // Trigger reactivity with the same name — the watcher's `() => route.name`
    // getter sees the same value, so the if-branch must not clear it.
    routeObj.name = 'organisatie-orgCode-orgId'
    await nextTick()
    expect(organisation.value?.name).toBe('Org')
  })
})
