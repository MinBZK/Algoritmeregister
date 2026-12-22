import { describe, it, expect } from 'vitest'

import { isOrgId } from '../../../app/utils/org-id'

describe('isOrgId', () => {
  it('accepts every TOOI-style prefixed code', () => {
    expect(isOrgId('gm0363')).toBe(true) // gemeente
    expect(isOrgId('mnre1034')).toBe(true) // ministerie
    expect(isOrgId('oorg12345')).toBe(true) // overig orgaan
    expect(isOrgId('pv27')).toBe(true) // provincie
    expect(isOrgId('so0753')).toBe(true) // samenwerkingsorgaan
    expect(isOrgId('ws0155')).toBe(true) // waterschap
    expect(isOrgId('zb123456')).toBe(true) // zbo
  })

  it('accepts plain numeric ids of 6 to 12 digits', () => {
    expect(isOrgId('953809')).toBe(true) // 6
    expect(isOrgId('9104351')).toBe(true) // 7 -- Liander N.V.
    expect(isOrgId('57743983')).toBe(true) // 8
    expect(isOrgId('123456789012')).toBe(true) // 12
    for (const len of [9, 10, 11]) {
      expect(isOrgId('1'.repeat(len))).toBe(true)
    }
  })

  it('rejects numeric ids outside that range', () => {
    for (const len of [1, 2, 3, 4, 5, 13, 14]) {
      expect(isOrgId('1'.repeat(len))).toBe(false)
    }
  })

  it('rejects prefixed codes with the wrong number of digits', () => {
    expect(isOrgId('gm036')).toBe(false)
    expect(isOrgId('gm03633')).toBe(false)
    expect(isOrgId('pv2')).toBe(false)
    expect(isOrgId('zb12345')).toBe(false)
  })

  it('rejects organisation slugs, which take the other redirect branch', () => {
    expect(isOrgId('gemeente-haarlem')).toBe(false)
    expect(isOrgId('')).toBe(false)
    expect(isOrgId('GM0363')).toBe(false)
  })

  // Regression: the pattern used to be a module-level /g regex, so `.test()`
  // advanced lastIndex and returned false on every second call for the same
  // input -- meaning every other visit to an org-id URL was redirected as if
  // it were a slug. Repeat-calling here is the whole point of this test.
  it('returns the same answer when called repeatedly with the same id', () => {
    for (let i = 0; i < 5; i++) {
      expect(isOrgId('gm0363')).toBe(true)
      expect(isOrgId('953809')).toBe(true)
    }
  })
})
