import type {
  Algoritme,
  HighlightedAlgoritme,
  Language,
  Suggestion,
} from '@/types/algoritme'
import type {
  AlgoritmeFilterData,
  AlgoritmeQuery,
  AlgoritmeSelectedFilter,
} from '@/types/filter/algoritme'

export type AlgoritmeQueryResult = {
  scores: number[] | null
  results: Algoritme[]
  total_count: number
  filter_data: AlgoritmeFilterData
  selected_filters: AlgoritmeSelectedFilter[]
}

export type SearchSuggestionResult = {
  algorithms: Suggestion[]
}

const sanitizeQuery = (query: AlgoritmeQuery) => {
  const payload = { ...query }
  if (!payload.searchtext) {
    delete payload.searchtext
  }
  return payload
}

/** The search and filters of a query, without the paging that only shapes
 * the result list -- what the selection download sends. */
export const selectionBody = (query: AlgoritmeQuery) => {
  const {
    page: _page,
    limit: _limit,
    sort_option: _sort,
    ...rest
  } = sanitizeQuery(query)
  return rest
}

const selectionDownloads = new Map<string, Promise<Blob>>()

/** The file for a selection, fetched once per search, file type and version
 * for the rest of the visit -- as the full download's useFetch already does. */
export const downloadSelection = (
  url: string,
  filetype: string,
  query: AlgoritmeQuery
): Promise<Blob> => {
  const body = selectionBody(query)
  const key = JSON.stringify([url, filetype, Object.entries(body).sort()])
  const cached = selectionDownloads.get(key)
  if (cached) return cached
  const request = $fetch<Blob>(url, {
    method: 'POST',
    query: { filetype },
    body,
    responseType: 'blob',
  }).catch((error: unknown) => {
    selectionDownloads.delete(key)
    throw error
  })
  selectionDownloads.set(key, request)
  return request
}

const getAll = (query: AlgoritmeQuery, language: Language) =>
  useFetch<AlgoritmeQueryResult>(`/algoritme/${encodeURIComponent(language)}`, {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'POST',
    body: sanitizeQuery(query),
  })

const fetchAll = (query: AlgoritmeQuery, language: Language) =>
  $fetch<AlgoritmeQueryResult>(`/algoritme/${encodeURIComponent(language)}`, {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'POST',
    body: sanitizeQuery(query),
  })

// 'Get' version of the getAll service, but does not seem to load properly.
// const getAll = (query: AlgoritmeQuery) => {
//   if (!query.searchtext) {
//     delete query.searchtext
//   }
//   return useFetch<AlgoritmeQueryResult>('/algoritme/', {
//     baseURL: useRuntimeConfig().public.apiBaseUrl,
//     query,
//   })
// }

const getOne = (id: string, language: Language) =>
  useFetch<Algoritme>(
    `/algoritme/${encodeURIComponent(language)}/${encodeURIComponent(id)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
    }
  )

const getCount = (column: string) =>
  useFetch<any>(`/db-count/${encodeURIComponent(column)}`, {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
  })

const getTotalCount = () =>
  useFetch<number>(`/algoritme/total-count`, {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
  })

const getHighlighted = (language: Language) =>
  useFetch<HighlightedAlgoritme[]>(
    `/precomputed/${encodeURIComponent(language)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
    }
  )

const getColumns = () =>
  // useFetch<[{ table_name: string; column_name: string; is_nullable: string }]>(
  useFetch<{ column_name: string; is_nullable: string }[]>(`/columns/`, {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
  })

const getCountWithFilledColumns = (columns: string[] | string) =>
  useFetch<any>(`/completeness/`, {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    query: { columns },
  })

const getApiStandard = (version: string) =>
  useFetch<any>('/v' + version.replace(/\./g, '_') + '/openapi.json', {
    baseURL: useRuntimeConfig().public.aanleverBaseUrl,
  })

const downloadAllUrl = (language: Language) => {
  return `${useRuntimeConfig().public.apiBaseUrl}/downloads/${encodeURIComponent(language)}`
}

const downloadAllPublishedVersionsUrl = (language: Language) => {
  return `${useRuntimeConfig().public.apiBaseUrl}/downloads/history/${encodeURIComponent(language)}`
}

const downloadOneUrl = (lars: string, language: Language) => {
  return `${
    useRuntimeConfig().public.apiBaseUrl
  }/downloads/algorithms/${encodeURIComponent(lars)}/${encodeURIComponent(language)}`
}

const downloadAllPublishedVersionsOneUrl = (
  lars: string,
  language: Language
) => {
  return `${
    useRuntimeConfig().public.apiBaseUrl
  }/downloads/history/algorithms/${encodeURIComponent(lars)}/${encodeURIComponent(language)}`
}

const getSearchSuggestion = (search: string, language: Language) =>
  $fetch<SearchSuggestionResult>(
    `/suggestion/${encodeURIComponent(language)}/${encodeURIComponent(search)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
    }
  )

const getSimilar = (lars: string, language: Language) => {
  return useFetch<AlgoritmeQueryResult>(
    `/algoritme/${encodeURIComponent(language)}/similar/${encodeURIComponent(lars)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
    }
  )
}

export default {
  getAll,
  fetchAll,
  getOne,
  getCount,
  getHighlighted,
  getTotalCount,
  getColumns,
  getCountWithFilledColumns,
  getApiStandard,
  downloadAllUrl,
  downloadAllPublishedVersionsUrl,
  downloadOneUrl,
  downloadAllPublishedVersionsOneUrl,
  getSearchSuggestion,
  getSimilar,
}
