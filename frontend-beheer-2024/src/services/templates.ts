import { AxiosRequestConfig } from 'axios'
import { backendRequest } from '.'
import { TemplateListResponse, TemplateResponse } from '@/types/templates'
import { Language } from '@/types/misc'

export async function getTemplateList(
  standardVersion: string,
  language: Language
): Promise<TemplateListResponse> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `templates/${standardVersion}/${language}`,
  }
  return backendRequest(request)
}

export async function getTemplate(
  standardVersion: string,
  id: string,
  language: Language
): Promise<TemplateResponse> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `templates/${standardVersion}/${language}/${id}`,
  }
  return backendRequest(request)
}
