import { describe, it, expect } from 'vitest'

import { addMissingTableCaptions } from '../../../app/composables/useAkTableCaptions'

describe('addMissingTableCaptions', () => {
  it('adds a caption from the nearest preceding h2', () => {
    const html =
      '<h2 id="cijfers">Cijfers</h2><p>Tekst.</p><table><thead><tr><th>Kolom</th></tr></thead></table>'
    const result = addMissingTableCaptions(html)
    expect(result).toContain(
      '<table><caption class="visually-hidden">Cijfers</caption>'
    )
  })

  it('prefers the nearest heading over an earlier one', () => {
    const html =
      '<h2 id="a">Eerste</h2><table></table><h2 id="b">Tweede</h2><table></table>'
    const result = addMissingTableCaptions(html)
    const tables = result.match(/<caption class="visually-hidden">([^<]*)</g)
    expect(tables).toEqual([
      '<caption class="visually-hidden">Eerste<',
      '<caption class="visually-hidden">Tweede<',
    ])
  })

  it('nests under the nearest h3 when one is closer than the h2', () => {
    const html = '<h2 id="a">Rubriek</h2><h3 id="b">Sub</h3><table></table>'
    const result = addMissingTableCaptions(html)
    expect(result).toContain('<caption class="visually-hidden">Sub</caption>')
  })

  it('falls back to a generic label when no heading precedes the table', () => {
    const html = '<p>Tekst zonder kop ervoor.</p><table></table>'
    const result = addMissingTableCaptions(html)
    expect(result).toContain('<caption class="visually-hidden">Tabel</caption>')
  })

  it('strips nested inline markup from the derived caption text', () => {
    const html = '<h2 id="a">Kop met <code>code</code></h2><table></table>'
    const result = addMissingTableCaptions(html)
    expect(result).toContain(
      '<caption class="visually-hidden">Kop met code</caption>'
    )
  })

  it('preserves existing attributes on the table tag', () => {
    const html = '<h2 id="a">Kop</h2><table class="foo" data-x="1"></table>'
    const result = addMissingTableCaptions(html)
    expect(result).toContain(
      '<table class="foo" data-x="1"><caption class="visually-hidden">Kop</caption>'
    )
  })

  it('leaves html with no tables unchanged', () => {
    const html = '<h2 id="a">Kop</h2><p>Geen tabel hier.</p>'
    expect(addMissingTableCaptions(html)).toBe(html)
  })

  it('returns an empty string for an empty string', () => {
    expect(addMissingTableCaptions('')).toBe('')
  })

  it('stays fast when a heading contains an unclosed-tag stream (SonarQube dos hotspot regression)', () => {
    const evilHeading = ('<a ' + 'x'.repeat(1000)).repeat(2000)
    const html = `<h2 id="a">${evilHeading}</h2><table></table>`
    const start = performance.now()
    addMissingTableCaptions(html)
    expect(performance.now() - start).toBeLessThan(500)
  })
})
