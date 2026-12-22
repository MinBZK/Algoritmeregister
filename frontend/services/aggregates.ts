export interface DocumentCount {
  name: string
  identifier: string
  number_of_algorithmdescriptions: number
  show_page: boolean
  joined: boolean
  code: string
  org_id: string
  // True when the organisation has a real TOOI/ROO identity. Only set for grouped
  // maps; ROO-unknown groups are greyed out / non-interactive.
  known_in_roo?: boolean
}

export interface DataObject {
  key: string
  count: number
  showPage: boolean
  joined: boolean
  code: string
  orgId: string
  name?: string
}

export interface GeoJson {
  type: string
  name?: string
  features: Array<{
    type: string
    id?: string
    properties: {
      id: number
      jrstatcode?: string
      rubriek?: string
      statcode?: string
      statnaam?: string
      geometry_g?: string
      waterschap?: string
      KVK?: number
      od_code?: string
      od_naam?: string
      naam_alt?: string
    }
    bbox?: number[]
    geometry: {
      type: string
      coordinates: number[][][][]
    }
  }>
  crs: {
    type: string
    properties: {
      name: string
    }
  }
  bbox?: number[]
  numberMatched?: number
  numberReturned?: number
  timeStamp?: string
  totalFeatures?: number
}

export interface ToolTipData {
  orgName: string
  algoCount: number
  orgPage: string
  orgPageUrl: string
  classificationColour: string | undefined
  orgCode: string
  joined: boolean
  algoKey: string
  algoPublished: string
  orgId: string
}

export const OrganisationTypes = {
  Province: 'province',
  Municipality: 'municipality',
  WaterAuthority: 'waterAuthority',
  EnvironmentalService: 'environmentalService',
  SafetyRegion: 'safetyRegion',
  GGDRegion: 'ggdRegion',
  TaxCollaboration: 'taxCollaboration',
  JeugdzorgRegio: 'jeugdzorgregio',
} as const

/**
 * "Grouped" maps render one path per municipality grouped into a larger entity
 * (a collaboration / region). They share special behaviour: hovering a
 * municipality highlights the whole group, non-members are greyed and
 * non-hoverable, and the tooltip shows the group name. Keyed on `code`.
 */
export const GROUPED_MAP_TYPES: readonly string[] = [
  OrganisationTypes.TaxCollaboration,
  OrganisationTypes.JeugdzorgRegio,
]

export const isGroupedMapType = (organisationType: string): boolean =>
  GROUPED_MAP_TYPES.includes(organisationType)

/**
 * Count for a map's tab badge. For grouped maps the rows are member
 * municipalities, so count distinct groups (by `code`); for every other map type
 * each row already is one organisation.
 */
export const countMapOrganisations = (
  organisationType: string,
  data: DocumentCount[]
): number =>
  isGroupedMapType(organisationType)
    ? new Set(data.map((r) => r.code)).size
    : data.length

/**
 * Where a map tooltip's "more info" link points. An organisation gets its own
 * page once it has something to show there (published algorithms, or an
 * explicitly enabled info page); the two fallbacks explain *why* there is no
 * page instead of linking to an empty one.
 *
 * `localePath` is injected rather than imported so this stays pure and testable
 * outside a Nuxt runtime.
 */
export const resolveOrgPageUrl = (
  localePath: (path: string) => string,
  orgId: string,
  isJoined: boolean,
  algoCount: number,
  isOrgInfoPage: boolean
): string => {
  if ((isJoined && algoCount >= 1) || isOrgInfoPage) {
    return localePath('organisatie') + '/' + orgId
  }
  if (isJoined) return localePath('/map/organisatie-niet-gepubliceerd')
  return localePath('/map/organisatie-niet-aangesloten')
}

/**
 * Tooltip position relative to the cursor. Mobile shows a wider, centred
 * tooltip so it stays on screen; the environmental-service map is drawn at a
 * different scale, so it needs its own horizontal offset on both breakpoints.
 */
export const tooltipOffsets = (
  isMobile: boolean,
  organisationType: string
): { left: number; top: number } => {
  const isEnvironmentalService =
    organisationType === OrganisationTypes.EnvironmentalService
  if (isMobile) {
    return { left: isEnvironmentalService ? -15 : -120, top: -40 }
  }
  return { left: isEnvironmentalService ? 150 : 60, top: -12 }
}

/**
 * Name shown in the tooltip. Grouped maps carry the group name on the tooltip
 * row itself; the other maps take it from whichever GeoJSON property that
 * particular map file uses for the organisation name.
 */
export const resolveOrgName = (
  properties: {
    tooltips: DataObject[]
    statnaam?: string
    waterschap?: string
    od_naam?: string
  },
  isGrouped: boolean
): string => {
  if (isGrouped) return properties.tooltips[0]?.name ?? ''
  return (
    properties.statnaam || properties.waterschap || properties.od_naam || ''
  )
}
