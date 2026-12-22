import { describe, it, expect } from 'vitest'

import {
  countMapOrganisations,
  isGroupedMapType,
  OrganisationTypes,
  resolveOrgName,
  resolveOrgPageUrl,
  tooltipOffsets,
} from '../../../services/aggregates'
import type { DataObject, DocumentCount } from '../../../services/aggregates'

const row = (code: string): DocumentCount =>
  ({ code }) as unknown as DocumentCount

describe('isGroupedMapType', () => {
  it('is true for the grouped maps (tax + jeugdzorg)', () => {
    expect(isGroupedMapType(OrganisationTypes.TaxCollaboration)).toBe(true)
    expect(isGroupedMapType(OrganisationTypes.JeugdzorgRegio)).toBe(true)
  })

  it('is false for ungrouped maps', () => {
    expect(isGroupedMapType(OrganisationTypes.Municipality)).toBe(false)
    expect(isGroupedMapType('')).toBe(false)
  })
})

describe('countMapOrganisations', () => {
  it('counts distinct groups (by code) for grouped maps', () => {
    // 3 member municipalities across 2 groups
    const data = [row('cocensus'), row('cocensus'), row('bsgw')]
    expect(
      countMapOrganisations(OrganisationTypes.TaxCollaboration, data)
    ).toBe(2)
    expect(countMapOrganisations(OrganisationTypes.JeugdzorgRegio, data)).toBe(
      2
    )
  })

  it('counts rows directly for other map types', () => {
    const data = [row('a'), row('b'), row('c')]
    expect(countMapOrganisations(OrganisationTypes.Municipality, data)).toBe(3)
  })

  it('returns 0 for an empty dataset', () => {
    expect(countMapOrganisations(OrganisationTypes.TaxCollaboration, [])).toBe(
      0
    )
    expect(countMapOrganisations(OrganisationTypes.Municipality, [])).toBe(0)
  })
})

// These three back the map tooltip (BaseMapSvg.vue). They were nested ternaries
// inside the component (SonarQube typescript:S3776, Cognitive Complexity 17)
// with no test coverage; extracting them here made them reachable.
const localePath = (path: string) =>
  `/nl${path.startsWith('/') ? path : '/' + path}`

describe('resolveOrgPageUrl', () => {
  it('links to the organisation page when it has published algorithms', () => {
    expect(resolveOrgPageUrl(localePath, 'gm0363', true, 3, false)).toBe(
      '/nl/organisatie/gm0363'
    )
  })

  it('links to the organisation page when an info page is enabled, even with no algorithms', () => {
    expect(resolveOrgPageUrl(localePath, 'gm0363', false, 0, true)).toBe(
      '/nl/organisatie/gm0363'
    )
  })

  it('explains "joined but nothing published" for a joined org without algorithms', () => {
    expect(resolveOrgPageUrl(localePath, 'gm0363', true, 0, false)).toBe(
      '/nl/map/organisatie-niet-gepubliceerd'
    )
  })

  it('explains "not joined" for an org that never joined', () => {
    expect(resolveOrgPageUrl(localePath, 'gm0363', false, 0, false)).toBe(
      '/nl/map/organisatie-niet-aangesloten'
    )
  })
})

describe('tooltipOffsets', () => {
  it('shifts further left and higher on mobile', () => {
    expect(tooltipOffsets(true, OrganisationTypes.Municipality)).toEqual({
      left: -120,
      top: -40,
    })
  })

  it('uses its own horizontal offset for the environmental-service map', () => {
    expect(
      tooltipOffsets(true, OrganisationTypes.EnvironmentalService)
    ).toEqual({ left: -15, top: -40 })
    expect(
      tooltipOffsets(false, OrganisationTypes.EnvironmentalService)
    ).toEqual({ left: 150, top: -12 })
  })

  it('uses the default desktop offset for other maps', () => {
    expect(tooltipOffsets(false, OrganisationTypes.Municipality)).toEqual({
      left: 60,
      top: -12,
    })
  })
})

describe('resolveOrgName', () => {
  const tooltip = (name?: string) => ({ name }) as unknown as DataObject

  it('takes the group name from the tooltip row on grouped maps', () => {
    expect(
      resolveOrgName(
        { tooltips: [tooltip('Cocensus')], statnaam: 'Haarlem' },
        true
      )
    ).toBe('Cocensus')
  })

  it('falls back to an empty string when a grouped row has no name', () => {
    expect(resolveOrgName({ tooltips: [tooltip(undefined)] }, true)).toBe('')
    expect(resolveOrgName({ tooltips: [] }, true)).toBe('')
  })

  it('uses whichever GeoJSON name property the map file provides', () => {
    expect(resolveOrgName({ tooltips: [], statnaam: 'Haarlem' }, false)).toBe(
      'Haarlem'
    )
    expect(
      resolveOrgName({ tooltips: [], waterschap: 'Hunze en Aa' }, false)
    ).toBe('Hunze en Aa')
    expect(resolveOrgName({ tooltips: [], od_naam: 'ODMH' }, false)).toBe(
      'ODMH'
    )
  })

  it('returns an empty string when no name property is present', () => {
    expect(resolveOrgName({ tooltips: [] }, false)).toBe('')
  })
})
