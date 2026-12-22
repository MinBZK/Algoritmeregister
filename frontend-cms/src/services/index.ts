import axios, { AxiosRequestConfig, AxiosResponse } from 'axios'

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

// Copied from frontend-beheer-2024/src/services/index.ts -- see
// the internal design notes, D1's "over te nemen" list. baseURL and
// the Authorization header are injected globally by the interceptor set up
// in main.ts, so callers only ever pass a relative `url`.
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
        reject(
          new BackendError(
            error.response?.status ?? 0,
            error.response?.data?.detail ?? 'Er is iets misgegaan.'
          )
        )
      })
  })
}
