import { describe, it, expect, vi, afterEach } from 'vitest'

vi.mock('vuetify', () => ({ useTheme: () => ({ change: vi.fn() }) }))

const { initialScheme, readStoredScheme } = await import('./useColorScheme')

function mockDarkPreference(prefersDark: boolean) {
  vi.stubGlobal(
    'matchMedia',
    vi.fn(() => ({ matches: prefersDark }))
  )
  window.matchMedia = globalThis.matchMedia
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  window.localStorage.clear()
})

describe('readStoredScheme', () => {
  it('returns a valid stored choice', () => {
    window.localStorage.setItem('cms-color-scheme', 'dark')
    expect(readStoredScheme()).toBe('dark')
  })

  it('ignores anything that is not light or dark', () => {
    window.localStorage.setItem('cms-color-scheme', 'purple')
    expect(readStoredScheme()).toBeNull()
  })

  it('treats unavailable storage as "no choice"', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    expect(readStoredScheme()).toBeNull()
  })
})

describe('initialScheme', () => {
  it('prefers the stored choice over the system setting', () => {
    window.localStorage.setItem('cms-color-scheme', 'light')
    mockDarkPreference(true)
    expect(initialScheme()).toBe('light')
  })

  it('falls back to the system setting', () => {
    mockDarkPreference(true)
    expect(initialScheme()).toBe('dark')
    mockDarkPreference(false)
    expect(initialScheme()).toBe('light')
  })
})
