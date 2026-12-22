import type { RouteLocationRaw } from 'vue-router'

export interface FastApiResponse {
  status: number | null
  data: unknown

  [key: string]: unknown
}

/** One entry of FastAPI's 422 `detail` array; `loc` is `['body', <field>]`. */
export interface ValidationErrorDetail {
  loc: (string | number)[]
  msg: string
  type: string
}

/** Shape that `backendRequest` rejects with; see services/index.ts. */
export interface BackendRequestError {
  status: number
  data: unknown
}

export interface Breadcrumb {
  title: string
  href?: string
  to?: RouteLocationRaw
}

// Re-export generated OpenAPI types (admin/aanlever API).
// Import via: import type { components } from '@/types'
// Access schemas via: components['schemas']['SchemaName']
export type { components, operations, paths } from './api'
