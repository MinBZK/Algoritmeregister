import { describe, it, expect } from 'vitest'

import {
  BRAND_BLUE,
  TREEMAP_MIN,
  WHITE,
} from '../../../app/utils/dashboard-colors'

describe('dashboard-colors', () => {
  it('exposes the brand hex colour constants used by JS chart libraries', () => {
    expect(BRAND_BLUE).toBe('#154273')
    expect(TREEMAP_MIN).toBe('#3f6f9f')
    expect(WHITE).toBe('#ffffff')
  })
})
