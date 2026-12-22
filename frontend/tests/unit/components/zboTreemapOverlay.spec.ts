// zboTreemapOverlay.ts was split out of ZboTreemapHighcharts.vue explicitly so it
// could be tested, but never got a spec. `sizeBucket` was extracted while removing
// the nested ternaries flagged by SonarQube (typescript:S3358) in both this module
// and ZboTreemapD3.vue, which now share it.
import { describe, it, expect } from 'vitest'

import {
  computeLineClamp,
  sizeBucket,
} from '../../../app/components/dashboard/zboTreemapOverlay'

describe('sizeBucket', () => {
  it('returns the smallest bucket below the first threshold', () => {
    expect(sizeBucket(0, 50, 80)).toBe(1)
    expect(sizeBucket(49, 50, 80)).toBe(1)
  })

  it('returns the middle bucket between the thresholds', () => {
    expect(sizeBucket(50, 50, 80)).toBe(2)
    expect(sizeBucket(79, 50, 80)).toBe(2)
  })

  it('returns the largest bucket at and above the second threshold', () => {
    expect(sizeBucket(80, 50, 80)).toBe(3)
    expect(sizeBucket(1000, 50, 80)).toBe(3)
  })
})

describe('computeLineClamp', () => {
  it('allows three lines on a tile that is roomy both ways', () => {
    expect(computeLineClamp(200, 200, false)).toBe(3)
  })

  it('is limited by whichever dimension is tightest', () => {
    // Roomy height, narrow width -> the width bucket wins.
    expect(computeLineClamp(80, 200, false)).toBe(2)
    // Roomy width, short height -> the height bucket wins.
    expect(computeLineClamp(200, 50, false)).toBe(2)
  })

  it('gives up one line when a count line is shown below the name', () => {
    expect(computeLineClamp(200, 200, true)).toBe(2)
    expect(computeLineClamp(80, 200, true)).toBe(1)
  })

  it('never drops below a single line, even on the smallest tile with a count', () => {
    expect(computeLineClamp(10, 10, true)).toBe(1)
    expect(computeLineClamp(10, 10, false)).toBe(1)
  })
})
