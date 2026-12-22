// Central, enum-like definition of the mini-trend panels (status + publication
// category). Each entry pairs a canonical (Dutch) value — exactly as the backend
// returns it — with its i18n label key and line colour. The array order is the
// display order of the three charts. This is the single source of truth: the
// dashboard reads label, colour and order from here, so no values are hardcoded
// in the page or split across colour maps.

import { BRAND_BLUE } from './dashboard-colors'

export interface MiniTrendCategory {
  value: string // canonical (Dutch) value the backend returns
  labelKey: string // i18n key for the chart title / legend
  color: string // line colour
}

// Status lifecycle values (match backend `status` permitted_values).
export const STATUS_CATEGORIES = [
  { value: 'In gebruik', labelKey: 'dashboard.statusInUse', color: BRAND_BLUE },
  {
    value: 'In ontwikkeling',
    labelKey: 'dashboard.statusInDevelopment',
    color: '#39870c',
  },
  {
    value: 'Buiten gebruik',
    labelKey: 'dashboard.statusOutOfUse',
    color: '#d9822b',
  },
] as const satisfies readonly MiniTrendCategory[]

// Publication categories (match backend `publication_category` permitted_values).
export const PUBCAT_CATEGORIES = [
  {
    value: 'Hoog-risico AI-systeem',
    labelKey: 'dashboard.pubcatHighRisk',
    color: '#a90061',
  },
  {
    value: 'Impactvolle algoritmes',
    labelKey: 'dashboard.pubcatImpactful',
    color: BRAND_BLUE,
  },
  {
    value: 'Overige algoritmes',
    labelKey: 'dashboard.pubcatOther',
    color: '#39870c',
  },
] as const satisfies readonly MiniTrendCategory[]

// Enum-like unions derived from the config, for type-safe references elsewhere.
export type StatusValue = (typeof STATUS_CATEGORIES)[number]['value']
export type PublicationCategoryValue =
  (typeof PUBCAT_CATEGORIES)[number]['value']
