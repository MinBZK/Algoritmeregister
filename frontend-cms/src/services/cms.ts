import { AxiosRequestConfig, AxiosResponse } from 'axios'
import { backendRequest } from '@/services'

// Calls the skeleton route (backend/app/routers/cms.py) -- proves the
// Role.ContentEditor gate end-to-end from the UI, nothing more.
export function ping(): Promise<AxiosResponse<string>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: 'cms/ping',
  }
  return backendRequest(request)
}
