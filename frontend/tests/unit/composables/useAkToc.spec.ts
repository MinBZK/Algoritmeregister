import { describe, it, expect } from 'vitest'

import { extractAkToc } from '../../../app/composables/useAkToc'

describe('extractAkToc', () => {
  it('nests h3 under the nearest preceding h2', () => {
    const html = `
      <h2 id="rekenregels">Rekenregels</h2>
      <p>Tekst.</p>
      <h3 id="sub-kop">Sub kop</h3>
      <h2 id="voorbeelden">Voorbeelden</h2>
    `
    const toc = extractAkToc(html)
    expect(toc).toHaveLength(2)
    expect(toc[0].id).toBe('rekenregels')
    expect(toc[0].children).toHaveLength(1)
    expect(toc[0].children[0].id).toBe('sub-kop')
    expect(toc[1].id).toBe('voorbeelden')
    expect(toc[1].children).toHaveLength(0)
  })

  it('returns an empty list for HTML with no headings', () => {
    expect(extractAkToc('<p>Geen koppen hier.</p>')).toEqual([])
  })

  it('returns an empty list for an empty string', () => {
    expect(extractAkToc('')).toEqual([])
  })

  // Real render_ak_markdown() output: an attr_list-annotated heading (e.g.
  // "## Vereisten ontwerpfase { data-search-exclude }", real in
  // levenscyclus/ontwerp.md) puts `id` AFTER another attribute, not first --
  // verified against the actual renderer, not assumed.
  it('finds id when it is not the first attribute', () => {
    const html =
      '<h2 data-search-exclude="data-search-exclude" id="vereisten">Vereisten</h2>'
    const toc = extractAkToc(html)
    expect(toc).toHaveLength(1)
    expect(toc[0].id).toBe('vereisten')
    expect(toc[0].text).toBe('Vereisten')
  })

  it('strips nested inline markup from the label text', () => {
    const html = '<h3 id="sub-kop-met-code">Sub kop met <code>code</code></h3>'
    const result = extractAkToc(html)
    expect(result[0].text).toBe('Sub kop met code')
  })

  it('drops an h3 with no preceding h2 into the top level instead of losing it', () => {
    const html = '<h3 id="orphan">Orphan</h3>'
    const toc = extractAkToc(html)
    expect(toc).toHaveLength(1)
    expect(toc[0].id).toBe('orphan')
  })

  it('ignores headings without an id attribute', () => {
    const html = '<h2>Zonder id</h2><h2 id="met-id">Met id</h2>'
    const toc = extractAkToc(html)
    expect(toc).toHaveLength(1)
    expect(toc[0].id).toBe('met-id')
  })
})
