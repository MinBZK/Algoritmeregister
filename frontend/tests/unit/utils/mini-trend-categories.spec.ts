import { describe, expect, it } from 'vitest'

import nl from '../../../locales/nl.json'
import standard from '../../../standard-config/v1_0.json'
import {
  PUBCAT_CATEGORIES,
  STATUS_CATEGORIES,
} from '../../../app/utils/mini-trend-categories'

const permitted = (field: 'status' | 'publication_category') =>
  standard.AlgorithmIn.properties[field].permitted_values

const translation = (key: string) =>
  key
    .split('.')
    .reduce<unknown>(
      (node, part) => (node as Record<string, unknown>)?.[part],
      nl
    )

// The dashboard filters trend data on these values, so a spelling that drifts
// from the metadata standard silently empties a chart.
describe('mini-trend categories', () => {
  it('uses exactly the permitted status values of the standard', () => {
    expect(STATUS_CATEGORIES.map((c) => c.value).sort()).toEqual(
      [...permitted('status')].sort()
    )
  })

  it('uses exactly the permitted publication categories of the standard', () => {
    expect(PUBCAT_CATEGORIES.map((c) => c.value).sort()).toEqual(
      [...permitted('publication_category')].sort()
    )
  })

  it('has a Dutch label for every category', () => {
    for (const category of [...STATUS_CATEGORIES, ...PUBCAT_CATEGORIES]) {
      expect(typeof translation(category.labelKey), category.labelKey).toBe(
        'string'
      )
    }
  })
})
