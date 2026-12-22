import type { DocumentCount } from '@/services/aggregates'

export interface OrganisationTop20 {
  name: string
  count: number
}

export interface PublicationCategoriesCount {
  category: string
  count: number
}

export interface MonthlyCount {
  date: string
  count: number
}

// One line of a mini-trend panel (status or publication category), normalized by
// the service layer: the canonical (Dutch) value plus its monthly point-in-time
// counts. The backend wraps this value under `status` or `category`; the service
// maps both onto `value` so the app deals with a single type.
export interface MiniTrendSeries {
  value: string
  data: MonthlyCount[]
}

export interface MonthRange {
  from: string
  to: string
}

// One selectable line in a (multi-series) trend chart. The dates of all series
// in an item share the same monthly axis (built server-side by create_dict).
export interface TrendSeries {
  name: string
  data: MonthlyCount[]
  color?: string
}

export interface DashboardItem {
  show: boolean
  title: string
  count?: number
  description: string
  legendaDescription?: string
  showTable: boolean
  trendSeries?: TrendSeries[]
  // The three lines of a mini-trend panel (status or publication category),
  // rendered as separate mini charts sharing one period window (`range`).
  miniSeries?: TrendSeries[]
  range?: MonthRange
  categoryData?: PublicationCategoriesCount[]
  chartXAxisLabel?: string
  chartYAxisLabel?: string
  icon: string
}

export interface DashboardMap {
  show: boolean
  organisationType: string
  title: string
  count: number
  description: string
  clickOn: string
  mapLabel: string
  icon: string
  geojsonFile: string
  initialData?: DocumentCount[]
}

export interface ZboCount {
  name: string | null
  org_id: string
  count: number
}

export interface DashboardZbo {
  show: boolean
  title: string
  description: string
  icon: string
  data: ZboCount[]
}

export interface NationalOrganisationsCount {
  name: string
  Total: number
  KD: number
  UTO: number
  BOO: number
  Overig: number
}

export interface NationalOrganisationsCountDashboard {
  name: string
  display_name: string
  Total: number
  KD: number
  Agentschap: number
  Overig: number
  org_id?: string
}

// One row per ministry: number of published algorithm descriptions rolling up to the
// ministry, split by the three publication categories (high-risk AI systems, impactful,
// other) + a Total. The `*_value` fields hold the exact per-language stored
// publication_category string, used to build the `?publicationcategory=` click-through link.
export interface PublicationCategoryPerMinistryDashboard {
  name: string
  display_name: string
  org_id?: string
  total: number
  high_risk: number
  impactful: number
  other: number
  high_risk_value: string
  impactful_value: string
  other_value: string
}
