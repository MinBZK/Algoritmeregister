import { describe, it, expect, beforeEach, vi } from 'vitest'

import { useSnackbarStore, SnackbarTheme } from './snackbar'

describe('useSnackbarStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.useFakeTimers()
  })

  it('starts hidden with no active item', () => {
    const snackbar = useSnackbarStore()
    expect(snackbar.show).toBe(false)
    expect(snackbar.activeItem).toBeUndefined()
  })

  it('shows the first added item', () => {
    const snackbar = useSnackbarStore()
    snackbar.add({ message: 'hello', theme: SnackbarTheme.success })

    expect(snackbar.show).toBe(true)
    expect(snackbar.activeItem?.message).toBe('hello')
  })

  it('advances to the next item when showNext is called', () => {
    const snackbar = useSnackbarStore()
    snackbar.add({ message: 'one' })
    snackbar.add({ message: 'two' })

    expect(snackbar.activeItem?.message).toBe('one')
    snackbar.showNext()
    expect(snackbar.activeItem?.message).toBe('two')
  })

  it('auto-dismisses items after their duration', async () => {
    const snackbar = useSnackbarStore()
    snackbar.add({ message: 'one', duration: 100 })
    // The watch is registered with `deep: true`; flush microtasks first.
    await Promise.resolve()
    vi.advanceTimersByTime(100)
    await Promise.resolve()

    expect(snackbar.activeItem).toBeUndefined()
    expect(snackbar.show).toBe(false)
  })

  it('keeps the item visible when duration is 0 (sticky)', async () => {
    const snackbar = useSnackbarStore()
    snackbar.add({ message: 'persistent', duration: 0 })
    await Promise.resolve()
    vi.advanceTimersByTime(100000)
    await Promise.resolve()

    expect(snackbar.activeItem?.message).toBe('persistent')
  })
})
