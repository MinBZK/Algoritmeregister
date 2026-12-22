export type AkPageTreeNode = {
  id: number
  parent_id: number | null
  page_type: string
  slug: string
  path: string
  position: number
  depth: number
  in_navigation: boolean
  hide_path: boolean
  title: string | null
  summary: string | null
  is_published: boolean
}

export type AkTaxonomyTerm = {
  id: number
  taxonomy_type: string
  slug: string
  label: string
  position: number
  page_id: number | null
}

// One page's badge data (brok 3.4) -- fed into AkPageTags.vue for the
// `<!-- tags -->`/`<!-- tags-ai-act -->` placeholder blocks in body_html.
export type AkPageTags = {
  urn: string | null
  levenscyclus: AkTaxonomyTerm[]
  rollen: AkTaxonomyTerm[]
  onderwerp: AkTaxonomyTerm[]
  soort_toepassing: AkTaxonomyTerm[]
  risicogroep: AkTaxonomyTerm[]
  rol_ai_act: AkTaxonomyTerm[]
  transparantieverplichting: AkTaxonomyTerm[]
  systeemrisico: AkTaxonomyTerm[]
}

export type AkPageWithContent = {
  id: number
  path: string
  page_type: string
  title: string
  body: string | null
  body_html: string | null
  hide_toc: boolean
  allow_excel_export: boolean
  tags: AkPageTags
  meta_description: string
  is_preview: boolean
}

// One row of a related-pages table (brok 3.4) -- fed into
// AkRelatedPagesTable.vue / AkRelatedPagesSimpleTable.vue.
export type AkRelatedPage = {
  id: number
  path: string
  urn: string | null
  title: string
  summary: string | null
  page_type: string
  wetgeving: string | null
  rol: string[]
  levenscyclus: string[]
  onderwerp: string[]
}

export type AkGlossaryTerm = {
  term: string
  definition: string
  slug: string
}

export type AkSearchSnippetPart = {
  text: string
  match: boolean
}

export type AkSearchResult = {
  title: string
  path: string
  url: string
  page_type: string | null
  source_type: 'ak_page' | 'ak_glossary'
  section: string | null
  snippet: AkSearchSnippetPart[]
  extra_matches: number
}

export type AkSearchResponse = {
  results: AkSearchResult[]
  semantic: boolean
}

export type AkSearchSuggestion = {
  title: string
  path: string
}

const getNavigation = () =>
  useFetch<AkPageTreeNode[]>('/algoritmekader/navigation', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
  })

// slug matches app/crud/ak_chunk.py's glossary_anchor() -- the assistant's
// source citations link straight to #<slug> on this list.
const getGlossary = () =>
  useFetch<AkGlossaryTerm[]>('/algoritmekader/glossary', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
  })

// The page that holds the woordenlijst block now (ak_page.path).
const getGlossaryPage = () =>
  useFetch<{ path: string }>('/algoritmekader/glossary/page', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
  })

// `path` already starts with a `/` (matches ak_page.path), so it appends
// directly after the endpoint segment.
//
// Explicit `key` is required, not cosmetic: this function is called from
// [...path].vue's catch-all route, which Vue Router reuses as the same
// component instance across navigations between two AK pages (only params
// change). Without a key tied to `path`, useFetch's default key can end up
// shared across those calls, so a client-side navigation to a new AK page
// silently reuses the previous page's cached response/no-op instead of
// fetching -- reproduced via a real browser: clicking an in-body internal
// link left `page.body_html` from the *previous* page in place.
//
// `voorbeeld` is a CMS preview token ("Voorbeeld op website"): the API then
// returns the editor's unpublished snapshot instead of the live revision. It
// is part of the key so a preview never shares cached data with the live page.
const getPage = (path: string, voorbeeld?: string) =>
  useFetch<AkPageWithContent>(
    `/algoritmekader/page${path.split('/').map(encodeURIComponent).join('/')}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
      key: voorbeeld
        ? `ak-page${path}?voorbeeld=${voorbeeld}`
        : `ak-page${path}`,
      ...(voorbeeld && { query: { voorbeeld } }),
    }
  )

// For the three list_vereisten/maatregelen/hulpmiddelen macro placeholders
// (brok 3.4) -- unscoped, or scoped by taxonomy tag or by an outgoing
// relation to one specific page, per the placeholder's own resolved config
// (see useAkBodySegments.ts / replace_list_and_tag_macros() in the ETL
// importer). `key` is params-dependent for the same reason getPage()'s is:
// the rendering component instance can be reused across a client-side
// navigation between two AK pages (same v-for index, new config), so the
// fetch itself -- not just the component -- needs to know its inputs changed.
const getRelatedPages = (params: {
  pageType: string
  taxonomyType?: string
  taxonomyValue?: string
  relationTargetPath?: string
}) =>
  useFetch<AkRelatedPage[]>('/algoritmekader/pages', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    query: {
      page_type: params.pageType,
      taxonomy_type: params.taxonomyType,
      taxonomy_value: params.taxonomyValue,
      relation_target_path: params.relationTargetPath,
    },
    key: `ak-related-pages-${JSON.stringify(params)}`,
  })

// For the two reverse-listing macro placeholders
// (list_vereisten_on_maatregelen_page / list_maatregelen_on_hulpmiddelen_page,
// brok 3.4) -- the CURRENT page's own outgoing relations, resolved to
// display data.
const getPageRelated = (pageId: number, relationType: string) =>
  useFetch<AkRelatedPage[]>(
    `/algoritmekader/pages/${encodeURIComponent(pageId)}/related`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
      query: { relation_type: relationType },
      key: `ak-page-related-${pageId}-${relationType}`,
    }
  )

const search = (q: string) =>
  $fetch<AkSearchResponse>('/algoritmekader/search', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    query: { q },
  })

const getSearchSuggestions = (q: string) =>
  $fetch<AkSearchSuggestion[]>('/algoritmekader/search/suggestions', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    query: { q },
  })

export default {
  getNavigation,
  getPage,
  getRelatedPages,
  getPageRelated,
  getGlossary,
  getGlossaryPage,
  search,
  getSearchSuggestions,
}
