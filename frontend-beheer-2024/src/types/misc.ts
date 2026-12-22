import type { components } from '.'

export type Language = components['schemas']['Language']
export const Language = { NLD: 'NLD' } as const

// Aliased from generated OpenAPI spec — drift here will now be caught at typecheck.
export type SortOrder = components['schemas']['SortOrder']
