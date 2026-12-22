import { describe, it, expect } from 'vitest'
import {
  countWithoutHTMLTags,
  toRichTextFormat,
  sanitizeHtmlForQuill,
} from '@/utils/editor'

describe('countWithoutHTMLTags', () => {
  it('returns 0 for null', () => {
    expect(countWithoutHTMLTags(null)).toBe(0)
  })

  it('returns 0 for an empty string', () => {
    expect(countWithoutHTMLTags('')).toBe(0)
  })

  it('counts plain text length', () => {
    expect(countWithoutHTMLTags('hello')).toBe(5)
  })

  it('strips HTML tags before counting', () => {
    expect(countWithoutHTMLTags('<p>hello</p>')).toBe(5)
    expect(countWithoutHTMLTags('<strong>hi</strong> <em>there</em>')).toBe(8)
  })

  it('trims surrounding whitespace before counting', () => {
    expect(countWithoutHTMLTags('  hello  ')).toBe(5)
    expect(countWithoutHTMLTags('<p>  spaced  </p>')).toBe(6)
  })
})

describe('toRichTextFormat', () => {
  it('maps known semantic tags to their Quill format objects', () => {
    expect(toRichTextFormat(['strong'])).toEqual([
      { class: 'bold', type: '' },
    ])
    expect(toRichTextFormat(['ul'])).toEqual([
      { class: 'list', type: 'bullet' },
    ])
  })

  it('deduplicates equivalent tags (e.g. strong and b both → bold)', () => {
    expect(toRichTextFormat(['strong', 'b'])).toEqual([
      { class: 'bold', type: '' },
    ])
  })

  it('ignores unknown tags silently', () => {
    expect(toRichTextFormat(['unknown', 'em'])).toEqual([
      { class: 'italic', type: '' },
    ])
  })

  it('returns an empty array for an empty input', () => {
    expect(toRichTextFormat([])).toEqual([])
  })
})

describe('sanitizeHtmlForQuill', () => {
  it('returns empty string for empty or undefined input', () => {
    expect(sanitizeHtmlForQuill('')).toBe('')
  })

  it('strips the outer <div> wrapper', () => {
    expect(sanitizeHtmlForQuill('<div><p>x</p></div>')).toBe('<p>x</p>')
  })

  it('strips all <div> wrappers including nested ones', () => {
    expect(sanitizeHtmlForQuill('<div><div><p>x</p></div></div>')).toBe(
      '<p>x</p>'
    )
  })

  it('leaves non-div tags untouched', () => {
    expect(sanitizeHtmlForQuill('<p><strong>x</strong></p>')).toBe(
      '<p><strong>x</strong></p>'
    )
  })
})
