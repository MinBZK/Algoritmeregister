import { describe, it, expect, vi, beforeEach } from 'vitest'

import {
  findPassage,
  markPassage,
  PASSAGE_BLOCK_CLASS,
  PASSAGE_HIGHLIGHT,
} from '../../../app/composables/useSourcePassage'

// Zoals de importer het rendert: een begrip als <abbr> midden in een zin.
const BODY = `
<h2 id="vereiste">Vereiste</h2>
<p>Voor AI-systemen met een hoog <abbr title="kans maal ernst">risico</abbr> wordt een
systeem voor risicobeheer vastgesteld.</p>
<h2 id="toelichting">Toelichting</h2>
<p>Het systeem voor risicobeheer moet bestaan uit een gepland iteratief proces.</p>
<ul><li><p>Het systeem wordt periodiek geëvalueerd door een externe partij.</p></li></ul>
`

let root: HTMLElement

beforeEach(() => {
  document.body.innerHTML = `<div class="ak-body">${BODY}</div>`
  root = document.querySelector('.ak-body') as HTMLElement
})

describe('findPassage', () => {
  it('finds a passage across a glossary term, ignoring case and line breaks', () => {
    const range = findPassage(
      root,
      'voor AI-systemen met een hoog risico',
      'risicobeheer vastgesteld.'
    )
    expect(range?.toString().replace(/\s+/g, ' ')).toBe(
      'Voor AI-systemen met een hoog risico wordt een systeem voor risicobeheer vastgesteld.'
    )
  })

  it('runs from a paragraph into a list item', () => {
    const range = findPassage(
      root,
      'Het systeem voor risicobeheer',
      'door een externe partij.'
    )
    const text = range?.toString() ?? ''
    expect(text.startsWith('Het systeem voor risicobeheer')).toBe(true)
    expect(text.endsWith('door een externe partij.')).toBe(true)
  })

  it('matches whole words only, like the backend', () => {
    expect(findPassage(root, 'ereiste', '')).toBeNull()
  })

  it('never finds the passage in its own banner', () => {
    root.insertAdjacentHTML(
      'afterbegin',
      '<div data-bronpassage-melding><p>Die loopt van Het systeem voor risicobeheer tot proces.</p></div>'
    )
    const range = findPassage(
      root,
      'Het systeem voor risicobeheer',
      'iteratief proces.'
    )
    expect(
      range?.startContainer.parentElement?.closest('[data-bronpassage-melding]')
    ).toBeNull()
  })

  it('returns null when the text is no longer on the page', () => {
    expect(
      findPassage(root, 'Deze zin is herschreven', 'en staat er niet meer.')
    ).toBeNull()
  })
})

describe('markPassage', () => {
  it('marks the innermost blocks, makes the first focusable, and undoes all of it', () => {
    const set = vi.fn()
    const remove = vi.fn()
    vi.stubGlobal('Highlight', function Highlight() {})
    vi.stubGlobal('CSS', { highlights: { set, delete: remove } })
    const scrollIntoView = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = vi.fn()

    const range = findPassage(
      root,
      'Het systeem voor risicobeheer',
      'door een externe partij.'
    )
    const { clear, passage } = markPassage(range as Range)

    const marked = [...root.querySelectorAll(`.${PASSAGE_BLOCK_CLASS}`)]
    // Een lijstitem krijgt zijn kantlijn via de hele lijst, niet over zijn nummer heen.
    expect(marked.map((el) => el.tagName)).toEqual(['P', 'UL'])
    expect(passage).toBe(marked[0])
    expect(passage?.getAttribute('tabindex')).toBe('-1')
    expect(document.activeElement).not.toBe(passage)
    expect(set).toHaveBeenCalledWith(PASSAGE_HIGHLIGHT, expect.any(Object))

    clear()
    expect(root.querySelectorAll(`.${PASSAGE_BLOCK_CLASS}`)).toHaveLength(0)
    expect(marked[0]?.hasAttribute('tabindex')).toBe(false)
    expect(remove).toHaveBeenCalledWith(PASSAGE_HIGHLIGHT)
    vi.unstubAllGlobals()
    Element.prototype.scrollIntoView = scrollIntoView
  })

  it('puts the margin of a nested list item on the outermost list', () => {
    root.insertAdjacentHTML(
      'beforeend',
      '<ol><li><p>Stap een.</p><ul><li><p>Een genest punt in de lijst.</p></li></ul></li></ol>'
    )
    const range = findPassage(root, 'Een genest punt', 'in de lijst.')
    markPassage(range as Range)
    expect(
      [...root.querySelectorAll(`.${PASSAGE_BLOCK_CLASS}`)].map(
        (el) => el.tagName
      )
    ).toEqual(['OL'])
  })

  it('opens a collapsed expander so the passage can be seen and focused', () => {
    root.insertAdjacentHTML(
      'beforeend',
      '<details class="expander"><summary>Meer</summary><p>Een passage die dichtgeklapt staat.</p></details>'
    )
    const details = root.querySelector('details') as HTMLDetailsElement
    const range = findPassage(root, 'Een passage die', 'dichtgeklapt staat.')
    markPassage(range as Range)
    expect(details.open).toBe(true)
  })
})
