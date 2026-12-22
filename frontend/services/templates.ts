import type {
  StandardSupplier,
  AlgoritmeVersionTemplate,
} from '~~/types/sjablonen'
import type { Language } from '@/types/algoritme'

const getAllTemplates = (language: Language) => {
  return $fetch<StandardSupplier[]>(
    `templates/1.0/${encodeURIComponent(language)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
      method: 'GET',
    }
  )
}

const getTemplate = (language: Language, id: string) => {
  return useFetch<AlgoritmeVersionTemplate>(
    `templates/1.0/${encodeURIComponent(language)}/${encodeURIComponent(id)}`,
    {
      baseURL: useRuntimeConfig().public.apiBaseUrl,
    }
  )
}

export default {
  getAllTemplates,
  getTemplate,
}
