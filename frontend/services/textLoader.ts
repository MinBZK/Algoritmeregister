import type { SupportingText } from '@/types/textLoader'

// The whole CMS tree is ~113 kB and lands in the SSR payload of every page, so
// each route fetches only the groups it can reach. Route name (i18n suffix
// stripped) -> CMS group keys; a route that reads no CMS text maps to [].
//
// A route missing from this map falls back to the FULL tree, so a new page is
// never broken by it, only unoptimised. A wrong mapping, on the other hand,
// makes `p()` render its raw key -- when in doubt, leave the route out.
const ROUTE_GROUPS: Record<string, string[]> = {
  index: ['Home'],
  dashboard: ['Dashboard'],
  algoritme: ['Algoritmes-overzicht'],
  'algoritme-params': [],
  organisatie: ['Organisatie-overzicht'],
  'organisatie-params': ['Organisatie-details'],
  'algoritmekader-path': [],
  sjablonen: ['Sjablonen-overzicht'],
  'sjablonen-id': [],
  'map-organisatie-niet-aangesloten': ['Organisatie niet aangesloten'],
  'map-organisatie-niet-gepubliceerd': ['Organisatie niet gepubliceerd'],
  'footer-api': ['Footer: API'],
  'footer-archief': ['Footer: Archief'],
  'footer-contact': ['Footer: Contact'],
  'footer-cookies': ['Footer: Cookies'],
  'footer-copyright': ['Footer: Copyright'],
  'footer-kwetsbaarheid-melden': ['Footer: Kwetsbaarheid melden'],
  'footer-over': ['Footer: Over'],
  'footer-over-algoritmes': ['Footer: Over algoritmes'],
  'footer-privacyverklaring': ['Footer: Privacyverklaring'],
  'footer-registreer-je-algoritme': ['Footer: Registreer je algoritme'],
  'footer-release-notes': ['Footer: Release-notes'],
  'footer-sitemap': ['Footer: Sitemap'],
  'footer-soevereiniteit': ['Footer: Soevereiniteit'],
  'footer-toegankelijkheid': ['Footer: Toegankelijkheid'],
  'footer-vragen': ['Footer: Vragen'],
}

// Read by components that can appear on any mapped page (SearchBar).
const SHARED_GROUPS = ['Zoekbalk']

const getAllContent = () => {
  // Route names carry the locale as a `___nl` suffix under i18n's `prefix`
  // strategy; ROUTE_GROUPS is locale-independent.
  const routeName = String(useRoute().name ?? '').split('___')[0] ?? ''
  const pageGroups = ROUTE_GROUPS[routeName]

  // Keyed per route so a page's payload entry holds only its own groups; on
  // client-side navigation the next page fetches its own (small) set.
  const key = pageGroups
    ? `supporting-text-${routeName}`
    : 'supporting-text-all'

  return useFetch<SupportingText>(`/static-content`, {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
    ...(pageGroups && { query: { groups: [...pageGroups, ...SHARED_GROUPS] } }),
    key,
    dedupe: 'defer',
    // Data from API is already a POJO, but we need to ensure deep cloning for SSR safety
    transform: (data: SupportingText) => {
      // Deep clone to ensure no references to non-serializable objects
      // This is safe because the API returns plain JSON
      return structuredClone
        ? structuredClone(data)
        : JSON.parse(JSON.stringify(data))
    },
    getCachedData: (key) => {
      const nuxtApp = useNuxtApp()
      return nuxtApp.payload.data[key] || nuxtApp.static.data[key]
    },
  })
}

export { getAllContent }
