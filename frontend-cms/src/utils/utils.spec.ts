import { describe, it, expect } from 'vitest'
import { formatShortDate } from './formatDate'
import { publicationStatus } from './publicationStatus'
import { workspaceDefinition, workspaceForRoute } from './workspaces'

describe('publicationStatus', () => {
  it('is offline for a page that was never published', () => {
    expect(publicationStatus(false, true)).toEqual({
      variant: 'offline',
      label: 'Niet gepubliceerd',
    })
  })

  it('flags a published page with a waiting change as draft', () => {
    expect(publicationStatus(true, true).variant).toBe('draft')
  })

  it('is live when published without pending changes', () => {
    expect(publicationStatus(true, false)).toEqual({
      variant: 'live',
      label: 'Live',
    })
  })
})

describe('formatShortDate', () => {
  const now = new Date('2026-09-16T12:00:00')

  it('says "Vandaag" for today', () => {
    expect(formatShortDate('2026-09-16T08:30:00', now)).toBe('Vandaag')
  })

  it('shows day and month, without the full stop, within this year', () => {
    expect(formatShortDate('2026-08-12T10:00:00', now)).toBe('12 aug')
  })

  it('adds the year for an earlier year', () => {
    expect(formatShortDate('2025-08-12T10:00:00', now)).toBe('12 aug 2025')
  })

  it('shows a dash for a missing or broken value', () => {
    expect(formatShortDate(null, now)).toBe('—')
    expect(formatShortDate('geen datum', now)).toBe('—')
  })
})

describe('workspaceForRoute', () => {
  it.each([
    ['ak-pages', 'kader'],
    ['ak-page-edit', 'kader'],
    ['ar-content', 'register'],
    ['ar-field-edit', 'register'],
    ['media', 'media'],
    ['access-denied', 'kader'],
    [undefined, 'kader'],
  ])('maps %s to %s', (name, expected) => {
    expect(workspaceForRoute(name)).toBe(expected)
  })

  it('looks up the definition for a workspace', () => {
    expect(workspaceDefinition('media').to).toEqual({ name: 'media' })
  })
})
