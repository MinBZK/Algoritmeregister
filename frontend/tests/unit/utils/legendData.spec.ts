import { describe, it, expect, vi } from 'vitest'

import { useGeotopLegendData } from '../../../app/utils/legendData'

// legendData imports `useI18n` directly from 'vue-i18n' (not a Nuxt
// auto-import), so mock the module rather than stubbing a global. The
// passthrough `t` returns the key, letting us assert on the i18n keys used.
vi.mock('vue-i18n', () => ({
  useI18n: () => ({ t: (key: string) => key }),
}))

describe('useGeotopLegendData', () => {
  it('returns the three Geotop legend entries with translated titles', () => {
    const data = useGeotopLegendData()

    expect(data).toHaveLength(3)
    expect(data.map((d) => d.className)).toEqual([
      'legendgreen-background',
      'legendyellow-background',
      'legendwhite-background',
    ])
    expect(data.map((d) => d.title)).toEqual([
      'dashboard.legendGreen',
      'dashboard.legendYellow',
      'dashboard.legendWhite',
    ])
  })
})
