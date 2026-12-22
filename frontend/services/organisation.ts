import type { Language } from '@/types/algoritme'
import type { OrganisationQuery } from '@/types/filter/organisation'
import type {
  OrganisationCodeResponse,
  OrganisationPage,
  OrganisationQueryResult,
  OrganisationRelationResponse,
  OrganisationSearchSuggestionResponse,
  OrganisationChildRelationResponse,
} from '@/types/organisation'

const getOne = (orgId: string, language: Language) =>
  useFetch<OrganisationPage>(
    `/organisation-details/${encodeURIComponent(orgId)}/${encodeURIComponent(language)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
    }
  )

const sanitizeQuery = (query: OrganisationQuery) => {
  const payload = { ...query }
  if (!payload.searchtext) {
    delete payload.searchtext
  }
  return payload
}

const fetchMany = (query: OrganisationQuery, language: Language) =>
  $fetch<OrganisationQueryResult>(
    `/organisation/${encodeURIComponent(language)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
      method: 'POST',
      body: sanitizeQuery(query),
    }
  )

const getFullNameOrganisation = (search: string, language: Language) =>
  $fetch<OrganisationSearchSuggestionResponse | null>(
    `/organisation/${encodeURIComponent(language)}/${encodeURIComponent(search)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
    }
  )

const getCountOrganisation = (language: Language) =>
  useFetch<number>(`/organisation-count/${encodeURIComponent(language)}`, {
    baseURL: useRuntimeConfig().public.apiBaseUrl,
  })

const getOrgIdByCode = async (orgCode: string) => {
  return await $fetch<OrganisationCodeResponse>(
    `/organisation/${encodeURIComponent(orgCode)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
    }
  )
}

const getOrgRelationById = (orgId: string) => {
  return useFetch<OrganisationRelationResponse>(
    `/organisation-relation/${encodeURIComponent(orgId)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
    }
  )
}

const fetchOrgChildrenById = (language: Language, orgId: string) => {
  return $fetch<OrganisationChildRelationResponse>(
    `/organisation-child-relation/${encodeURIComponent(language)}/${encodeURIComponent(orgId)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
    }
  )
}

export default {
  getOne,
  fetchMany,
  getFullNameOrganisation,
  getCountOrganisation,
  getOrgIdByCode,
  getOrgRelationById,
  fetchOrgChildrenById,
}
