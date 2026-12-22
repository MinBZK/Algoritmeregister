import { describe, expect, it } from 'vitest'
import type { AkPageCmsTreeNode } from '@/types/ak'
import { isUrnConflict, pickDecision, urnCode, urnOwner } from './ak-urn'

describe('urnCode', () => {
  it('reads the prefix after the last colon', () => {
    expect(urnCode('urn:nl:ak:ver:aia-00')).toBe('aia')
    expect(urnCode('urn:nl:ak:mtr:owp-36')).toBe('owp')
  })

  it('reads a bare code and an empty value', () => {
    expect(urnCode('avg-14')).toBe('avg')
    expect(urnCode('')).toBe('')
  })
})

describe('pickDecision', () => {
  it('fills an empty field', () => {
    expect(pickDecision(null, 'avg')).toBe('fill')
    expect(pickDecision('  ', 'avg')).toBe('fill')
  })

  it('leaves a code that already uses the picked abbreviation', () => {
    expect(pickDecision('urn:nl:ak:ver:avg-03', 'avg')).toBe('same')
  })

  it('asks before replacing another abbreviation', () => {
    expect(pickDecision('urn:nl:ak:ver:aia-05', 'avg')).toBe('confirm')
  })

  it('asks before replacing a value it cannot read', () => {
    expect(pickDecision('iets anders', 'avg')).toBe('confirm')
  })
})

describe('urnOwner', () => {
  const pages = [
    { id: 1, urn: 'urn:nl:ak:ver:avg-03', title: 'Bewaartermijn' },
    { id: 2, urn: null, title: 'Zonder code' },
  ] as AkPageCmsTreeNode[]

  it('finds another page that already uses the typed code', () => {
    expect(urnOwner(' urn:nl:ak:ver:avg-03 ', pages, 2)?.title).toBe(
      'Bewaartermijn'
    )
  })

  it('ignores the page being edited, free codes and an empty field', () => {
    expect(urnOwner('urn:nl:ak:ver:avg-03', pages, 1)).toBeUndefined()
    expect(urnOwner('urn:nl:ak:ver:avg-04', pages, 2)).toBeUndefined()
    expect(urnOwner('', pages, 2)).toBeUndefined()
  })
})

describe('isUrnConflict', () => {
  it('recognises the backend refusing a code in use', () => {
    expect(
      isUrnConflict({
        status: 409,
        data: "AK_URN_EXISTS: 'urn:nl:ak:ver:avg-03' hoort al bij een andere pagina",
      })
    ).toBe(true)
  })

  it('leaves other failures alone', () => {
    expect(isUrnConflict({ status: 409, data: 'AK_PAGE_CONFLICT' })).toBe(false)
    expect(isUrnConflict({ status: 500, data: 'AK_URN_EXISTS' })).toBe(false)
    expect(isUrnConflict(null)).toBe(false)
  })
})
