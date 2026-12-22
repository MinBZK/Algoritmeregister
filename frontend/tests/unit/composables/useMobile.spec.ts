import { describe, it, expect, vi } from 'vitest'

import { useMobileBreakpoint } from '../../../app/composables/useMobile'

const smAndDownRef = ref(false)
const xsRef = ref(true)

vi.mock('vuetify', () => ({
  useDisplay: () => ({
    smAndDown: smAndDownRef,
    xs: xsRef,
  }),
}))

describe('useMobileBreakpoint', () => {
  it('returns Vuetify breakpoint refs as `medium` (smAndDown) and `small` (xs)', () => {
    const { medium, small } = useMobileBreakpoint()
    expect(medium).toBe(smAndDownRef)
    expect(small).toBe(xsRef)
  })

  it('the returned refs stay reactive to Vuetify breakpoint changes', () => {
    const { medium, small } = useMobileBreakpoint()
    smAndDownRef.value = true
    xsRef.value = false
    expect(medium.value).toBe(true)
    expect(small.value).toBe(false)
  })
})
