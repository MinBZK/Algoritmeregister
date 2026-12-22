import { GLOSSARY_DEFINITION_CLASS } from './useAkGlossaryTerms'

export const SEARCH_TERM_HIGHLIGHT = 'zoekterm'
export const SEARCH_TERM_NOTICE_ATTR = 'data-zoekterm-melding'

const SKIPPED = `script, style, noscript, [${SEARCH_TERM_NOTICE_ATTR}], [data-bronpassage-melding], .${GLOSSARY_DEFINITION_CLASS}`
const REGEX_SPECIAL = /[.*+?^${}()|[\]\\]/g

export const searchTerms = (value: string): string[] => [
  ...new Set(
    value
      .toLocaleLowerCase('nl')
      .split(/\s+/)
      .filter((term) => term.length >= 2)
  ),
]

export const termPattern = (terms: string[]): RegExp =>
  new RegExp(
    `(?<![\\p{L}\\p{N}])(?:${terms
      .map((term) => term.replace(REGEX_SPECIAL, '\\$&'))
      .join('|')})[\\p{L}\\p{N}]*`,
    'giu'
  )

const HTML_SPECIAL: Record<string, string> = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;',
}

const escapeHtml = (text: string): string =>
  text.replace(/[&<>"']/g, (char) => HTML_SPECIAL[char]!)

export const markTermsInText = (text: string, searchtext = ''): string => {
  const terms = searchTerms(searchtext)
  if (terms.length === 0) return escapeHtml(text)
  let html = ''
  let last = 0
  for (const match of text.matchAll(termPattern(terms))) {
    html +=
      escapeHtml(text.slice(last, match.index)) +
      `<mark>${escapeHtml(match[0])}</mark>`
    last = match.index + match[0].length
  }
  return html + escapeHtml(text.slice(last))
}

export const findTermRanges = (root: HTMLElement, terms: string[]): Range[] => {
  if (terms.length === 0) return []
  const pattern = termPattern(terms)
  const doc = root.ownerDocument
  const walker = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: (node) =>
      node.parentElement?.closest(SKIPPED)
        ? NodeFilter.FILTER_REJECT
        : NodeFilter.FILTER_ACCEPT,
  })
  const ranges: Range[] = []
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    for (const match of (node.textContent ?? '').matchAll(pattern)) {
      const range = doc.createRange()
      range.setStart(node, match.index)
      range.setEnd(node, match.index + match[0].length)
      ranges.push(range)
    }
  }
  return ranges
}

export const firstInSection = (
  ranges: Range[],
  section: Element | null | undefined
): Range | undefined =>
  (section &&
    ranges.find(
      (range) =>
        section.compareDocumentPosition(range.startContainer) &
        Node.DOCUMENT_POSITION_FOLLOWING
    )) ||
  ranges[0]

export const markTerms = (ranges: Range[]): (() => void) => {
  const highlights =
    typeof Highlight === 'function' ? globalThis.CSS?.highlights : undefined
  highlights?.set(SEARCH_TERM_HIGHLIGHT, new Highlight(...ranges))
  return () => highlights?.delete(SEARCH_TERM_HIGHLIGHT)
}
