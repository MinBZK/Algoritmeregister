import { useTheme } from 'vuetify'

export type ColorScheme = 'light' | 'dark'

const STORAGE_KEY = 'cms-color-scheme'

/**
 * The editor's own earlier choice, if the browser lets us read it. Storage can
 * be unavailable (private window, blocked site data), so a failure simply
 * means "no stored choice".
 */
export function readStoredScheme(): ColorScheme | null {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY)
    return value === 'light' || value === 'dark' ? value : null
  } catch {
    return null
  }
}

function storeScheme(scheme: ColorScheme): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, scheme)
  } catch {
    // Not remembering the choice is fine; the toggle still works.
  }
}

/** Stored choice first, then the operating system's preference. */
export function initialScheme(): ColorScheme {
  const stored = readStoredScheme()
  if (stored) return stored
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches
    ? 'dark'
    : 'light'
}

/**
 * Light/dark mode for the whole CMS. The design's tokens switch on
 * `<html data-theme>`; PrimeVue's darkModeSelector points at the same
 * attribute, and Vuetify's own theme is switched alongside so dialogs and
 * tables follow. See the internal design notes.
 */
export function useColorScheme() {
  const vuetifyTheme = useTheme()
  const scheme = ref<ColorScheme>(initialScheme())
  const isDark = computed(() => scheme.value === 'dark')

  watch(
    scheme,
    (value) => {
      document.documentElement.dataset.theme = value
      vuetifyTheme.change(value)
    },
    { immediate: true }
  )

  function toggle() {
    scheme.value = isDark.value ? 'light' : 'dark'
    storeScheme(scheme.value)
  }

  return { scheme, isDark, toggle }
}
