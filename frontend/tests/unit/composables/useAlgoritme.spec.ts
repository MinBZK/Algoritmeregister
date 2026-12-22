import { describe, it, expect, vi } from 'vitest'

import { useAlgoritme } from '../../../app/composables/useAlgoritme'

// Pinia-free useState replacement.
const stateStore = new Map<string, ReturnType<typeof ref>>()
const useStateMock = vi.fn(<T>(key: string, init: () => T) => {
  if (!stateStore.has(key)) stateStore.set(key, ref(init()))
  return stateStore.get(key)!
})

const routeObj = reactive<{ name: string | null }>({ name: 'algoritme-params' })
vi.stubGlobal('useState', useStateMock)
vi.stubGlobal('useRoute', () => routeObj)
vi.stubGlobal('watch', watch)

// Mock the service so getAndSetAlgoritme is exercisable without HTTP.
const getOneMock = vi.fn()
vi.mock('@/services/algoritme', () => ({
  default: { getOne: (...args: unknown[]) => getOneMock(...args) },
}))

describe('useAlgoritme', () => {
  it('initialises algoritme state to null', () => {
    stateStore.clear()
    routeObj.name = 'algoritme-params'
    const { algoritme } = useAlgoritme()
    expect(algoritme.value).toBeNull()
  })

  it('setAlgoritme updates the state ref', () => {
    stateStore.clear()
    const { algoritme, setAlgoritme } = useAlgoritme()
    setAlgoritme({ lars: 'l-1', name: 'Test' } as never)
    expect(algoritme.value?.lars).toBe('l-1')
  })

  it('getAndSetAlgoritme calls the service and stores the result', async () => {
    stateStore.clear()
    getOneMock.mockReturnValue({
      data: { value: { lars: 'l-2', name: 'Fetched' } },
    })

    const { algoritme, getAndSetAlgoritme } = useAlgoritme()
    await getAndSetAlgoritme('l-2')

    expect(getOneMock).toHaveBeenCalledWith('l-2', 'NLD')
    expect(algoritme.value?.lars).toBe('l-2')
  })

  it('clears the algoritme when the route navigates off algoritme-params', async () => {
    stateStore.clear()
    routeObj.name = 'algoritme-params'
    const { algoritme, setAlgoritme } = useAlgoritme()
    setAlgoritme({ lars: 'l-1' } as never)

    routeObj.name = 'organisatie-index'
    await nextTick()
    expect(algoritme.value).toBeNull()
  })

  it('preserves the algoritme on routes that include "algoritme-params"', async () => {
    stateStore.clear()
    routeObj.name = 'algoritme-params'
    const { algoritme, setAlgoritme } = useAlgoritme()
    setAlgoritme({ lars: 'l-1' } as never)

    // A nested route variant — still contains the prefix.
    routeObj.name = 'algoritme-params___nl'
    await nextTick()
    expect(algoritme.value?.lars).toBe('l-1')
  })
})
