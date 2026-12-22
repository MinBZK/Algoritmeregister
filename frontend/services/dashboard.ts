import type { DocumentCount } from './aggregates'
import type { Language } from '@/types/algoritme'
import type {
  MiniTrendSeries,
  MonthlyCount,
  NationalOrganisationsCountDashboard,
  OrganisationTop20,
  PublicationCategoriesCount,
  PublicationCategoryPerMinistryDashboard,
  ZboCount,
} from '@/types/dashboard'

const getJoinedOrg = () => {
  return useFetch<MonthlyCount[]>('/organisation/joined-permonth', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })
}

const getPublishedAlg = () => {
  return useFetch<MonthlyCount[]>('/algorithm/published-permonth', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })
}

const getJoinedOrgData = () =>
  $fetch<MonthlyCount[]>('/organisation/joined-permonth', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })

const getPublishedAlgData = () =>
  $fetch<MonthlyCount[]>('/algorithm/published-permonth', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })

const getStatusTrendData = async (
  language: Language
): Promise<MiniTrendSeries[]> => {
  const raw = await $fetch<{ status: string; data: MonthlyCount[] }[]>(
    `/algorithm/status-permonth/${encodeURIComponent(language)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
      method: 'GET',
    }
  )
  return raw.map((s) => ({ value: s.status, data: s.data }))
}

const getPubcatTrendData = async (
  language: Language
): Promise<MiniTrendSeries[]> => {
  const raw = await $fetch<{ category: string; data: MonthlyCount[] }[]>(
    `/algorithm/publication-categories-permonth/${encodeURIComponent(language)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
      method: 'GET',
    }
  )
  return raw.map((s) => ({ value: s.category, data: s.data }))
}

const getPublishingOrgData = () =>
  $fetch<MonthlyCount[]>('/organisation/publishing-permonth', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })

const getOrgTop20 = (language: Language) => {
  return useFetch<OrganisationTop20[]>(
    `/organisation/top-20/${encodeURIComponent(language)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
      method: 'GET',
    }
  )
}

const getPubCategories = (language: Language) => {
  return useFetch<PublicationCategoriesCount[]>(
    `/algorithm/publication-categories/${encodeURIComponent(language)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
      method: 'GET',
    }
  )
}

const getPubCategoriesData = (language: Language) =>
  $fetch<PublicationCategoriesCount[]>(
    `/algorithm/publication-categories/${encodeURIComponent(language)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
      method: 'GET',
    }
  )

const getNationalOrgs = (language: Language) => {
  return useFetch<NationalOrganisationsCountDashboard[]>(
    `/algorithm/national-organisations/${encodeURIComponent(language)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
      method: 'GET',
    }
  )
}

const getPublicationCategoriesPerMinistry = (language: Language) => {
  return useFetch<PublicationCategoryPerMinistryDashboard[]>(
    `/algorithm/publication-categories-per-ministry/${encodeURIComponent(language)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
      method: 'GET',
    }
  )
}

const getMunicipalityData = () => {
  return $fetch<DocumentCount[]>('/organisation/municipalities', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })
}

const getProvinceData = () => {
  return $fetch<DocumentCount[]>('/organisation/provinces', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })
}

const getWaterAuthorityData = () => {
  return $fetch<DocumentCount[]>('/organisation/water-authorities', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })
}

const getEnvironmentalServiceData = () => {
  return $fetch<DocumentCount[]>('/organisation/environmental-services', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })
}

const getSafetyData = () => {
  return $fetch<DocumentCount[]>('/organisation/safety-regions', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })
}

const getGGDRegionData = () => {
  return $fetch<DocumentCount[]>('/organisation/ggd-regions', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })
}

const getTaxCollaborationData = () => {
  return $fetch<DocumentCount[]>('/organisation/tax-collaborations', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })
}

const getJeugdzorgRegioData = () => {
  return $fetch<DocumentCount[]>('/organisation/jeugdzorgregios', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })
}

const getZboData = () =>
  $fetch<ZboCount[]>('/organisation/zbo', {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
    method: 'GET',
  })

export default {
  getJoinedOrg,
  getPublishedAlg,
  getJoinedOrgData,
  getPublishedAlgData,
  getPublishingOrgData,
  getPubCategoriesData,
  getStatusTrendData,
  getPubcatTrendData,
  getOrgTop20,
  getNationalOrgs,
  getPublicationCategoriesPerMinistry,
  getPubCategories,
  getMunicipalityData,
  getProvinceData,
  getWaterAuthorityData,
  getEnvironmentalServiceData,
  getSafetyData,
  getZboData,
  getGGDRegionData,
  getTaxCollaborationData,
  getJeugdzorgRegioData,
}
