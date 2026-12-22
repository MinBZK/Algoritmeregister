import { describe, it, expect, beforeEach } from 'vitest'

import {
  findTermRanges,
  firstInSection,
  markTerms,
  markTermsInText,
  searchTerms,
  termPattern,
} from '../../../app/composables/useSearchTermMarks'

let root: HTMLElement

beforeEach(() => {
  document.body.innerHTML = `<main>
    <div data-zoekterm-melding>Je zoekterm ‘jurist’ is gemarkeerd</div>
    <h1>Jurist</h1>
    <p>Juristen werken samen met een privacy-jurist.</p>
    <h2 id="taken">Taken</h2>
    <p>Een JURIST toetst. Een rechtsjurist niet.</p>
  </main>`
  root = document.querySelector('main') as HTMLElement
})

describe('searchTerms', () => {
  it('splits, lowercases and de-duplicates, dropping one-letter words', () => {
    expect(searchTerms('IAMA  dpia iama a')).toEqual(['iama', 'dpia'])
  })
})

describe('termPattern', () => {
  it('matches a term at the start of a word, including its longer forms', () => {
    const matches = 'Juristen, jurist en rechtsjurist'.match(
      termPattern(['jurist'])
    )
    expect(matches).toEqual(['Juristen', 'jurist'])
  })

  it('escapes regex characters in the search terms', () => {
    expect('c++ en c'.match(termPattern(['c++']))).toEqual(['c++'])
  })
})

describe('findTermRanges', () => {
  it('finds every occurrence outside the notices, case-insensitively', () => {
    const ranges = findTermRanges(root, ['jurist'])

    expect(ranges.map((range) => range.toString())).toEqual([
      'Jurist',
      'Juristen',
      'jurist',
      'JURIST',
    ])
  })

  it('finds nothing without terms', () => {
    expect(findTermRanges(root, [])).toEqual([])
  })
})

describe('firstInSection', () => {
  it('picks the first occurrence after the section heading', () => {
    const ranges = findTermRanges(root, ['jurist'])

    expect(
      firstInSection(ranges, root.querySelector('#taken'))?.toString()
    ).toBe('JURIST')
  })

  it('falls back to the first occurrence without a section', () => {
    const ranges = findTermRanges(root, ['jurist'])

    expect(firstInSection(ranges, null)?.toString()).toBe('Jurist')
  })
})

describe('markTerms', () => {
  it('is a no-op where the Highlight API is missing', () => {
    const clear = markTerms(findTermRanges(root, ['jurist']))

    expect(() => clear()).not.toThrow()
  })
})

describe('markTermsInText', () => {
  it('marks every search term in the text', () => {
    expect(markTermsInText('Parkeervergunning aanvragen', 'parkeer')).toBe(
      '<mark>Parkeervergunning</mark> aanvragen'
    )
  })

  it('escapes stored markup, marked or not', () => {
    expect(markTermsInText('<script>x</script> script', 'script')).toBe(
      '&lt;<mark>script</mark>&gt;x&lt;/<mark>script</mark>&gt; <mark>script</mark>'
    )
  })

  it('escapes the text without a search', () => {
    expect(markTermsInText('R&D <b>', '')).toBe('R&amp;D &lt;b&gt;')
  })

  it('treats regex characters in the search as text', () => {
    expect(markTermsInText('C++ en (beleid)', 'C++ beleid')).toBe(
      '<mark>C++</mark> en (<mark>beleid</mark>)'
    )
  })

  it('does not hang on a pattern that backtracks', () => {
    const start = performance.now()
    markTermsInText('a'.repeat(300), '(.|.|algoritme)*#')
    expect(performance.now() - start).toBeLessThan(100)
  })
})
