import axios, { AxiosRequestConfig, AxiosResponse } from 'axios'
import { MetaDataResponse } from '@/types/openapi'

export function isBackendUrl(url: string | undefined, apiUrl: string): boolean {
  if (!url || !/^([a-z][a-z0-9+.-]*:|\/\/)/i.test(url)) return true
  return url === apiUrl || url.startsWith(`${apiUrl}/`)
}

export class BackendError extends Error {
  readonly status: number
  readonly data: unknown

  constructor(status: number, data: unknown) {
    super(typeof data === 'string' ? data : `HTTP ${status}`)
    this.name = 'BackendError'
    this.status = status
    this.data = data
  }
}

export function backendRequest<FastApiResponse>(
  config: AxiosRequestConfig
): Promise<AxiosResponse<FastApiResponse>> {
  return new Promise((resolve, reject) => {
    axios(config)
      .then((response) => {
        resolve(response)
      })
      .catch((error) => {
        // Status 0 = no response from server (network error, CORS, offline).
        // The previous 500 fallback misreported those as server errors.
        // `data` is intentionally polymorphic: FastAPI 422 returns
        // detail as a list of `{loc, msg, type}` objects which downstream
        // validation-error handlers (e.g. form-data.ts handleValidationError)
        // .map() over. Other status codes return a string detail. Do NOT
        // normalise the shape here — callers depend on the raw structure.
        reject(
          new BackendError(
            error.response?.status ?? 0,
            error.response?.data?.detail ?? 'Er is iets misgegaan.'
          )
        )
      })
  })
}

export async function getMetaDataStandard(
  version: string
): Promise<MetaDataResponse> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `v${version.replace(/\./g, '_')}/openapi.json`,
  }
  return backendRequest(request)
}
