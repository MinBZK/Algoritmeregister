import { GLOSSARY_DEFINITION_CLASS } from './useAkGlossaryTerms'

// Blokken en woordgrenzen moeten gelijk blijven aan backend/app/services/rag/passage.py.
// Geen <mark>: dat breekt hydratatie van de v-html-inhoud.
const BLOCKS =
  'p,li,h1,h2,h3,h4,h5,h6,td,th,dt,dd,blockquote,pre,figcaption,caption'
export const PASSAGE_HIGHLIGHT = 'assistent-bron'
export const PASSAGE_BLOCK_CLASS = 'bronpassage'
export const PASSAGE_FOCUS_ATTR = 'data-bronpassage-focus'
// De balk en de live region noemen dezelfde woorden; die mogen niet zelf de passage zijn.
const PASSAGE_SKIP_ATTR = 'data-bronpassage-melding'

type Point = { node: Text; offset: number }

const normalize = (text: string) =>
  text.split(/\s+/).filter(Boolean).join(' ').toLowerCase()

const readText = (root: Element): { text: string; points: Point[] } => {
  const points: Point[] = []
  let text = ''
  let block: Element | null = null
  const space = (point: Point) => {
    if (text && !text.endsWith(' ')) {
      text += ' '
      points.push(point)
    }
  }
  const walker = root.ownerDocument.createTreeWalker(
    root,
    NodeFilter.SHOW_TEXT,
    {
      acceptNode: (node) =>
        node.parentElement?.closest(
          `[${PASSAGE_SKIP_ATTR}], .${GLOSSARY_DEFINITION_CLASS}`
        )
          ? NodeFilter.FILTER_REJECT
          : NodeFilter.FILTER_ACCEPT,
    }
  )
  for (
    let node = walker.nextNode() as Text | null;
    node;
    node = walker.nextNode() as Text | null
  ) {
    const owner = node.parentElement?.closest(BLOCKS) ?? null
    if (owner !== block) space({ node, offset: 0 })
    block = owner
    for (let i = 0; i < node.data.length; i++) {
      const char = node.data[i] ?? ''
      if (/\s/.test(char)) {
        space({ node, offset: i })
        continue
      }
      const lower = char.toLowerCase()
      text += lower.length === 1 ? lower : char
      points.push({ node, offset: i })
    }
  }
  return { text, points }
}

const wordIndex = (text: string, term: string, from = 0) =>
  ` ${text} `.indexOf(` ${term} `, from)

export const findPassage = (
  root: Element,
  start: string,
  end: string
): Range | null => {
  const first = normalize(start)
  if (!first) return null
  const { text, points } = readText(root)
  const from = wordIndex(text, first)
  if (from < 0) return null
  const last = normalize(end)
  const until = last ? wordIndex(text, last, from) : -1
  const stop = until >= 0 ? until + last.length - 1 : from + first.length - 1
  const startPoint = points[from]
  const endPoint = points[stop]
  if (!startPoint || !endPoint) return null
  const range = root.ownerDocument.createRange()
  range.setStart(startPoint.node, startPoint.offset)
  range.setEnd(endPoint.node, endPoint.offset + 1)
  return range
}

// Een pagina die tekst inkort, kan stoppen voor de eindwoorden.
export const reachesEnd = (range: Range, end: string) =>
  !!end && normalize(range.toString()).endsWith(normalize(end))

// Chromium meldt een schermlezer wel een nieuwe markering, maar niet het weghalen
// ervan: NVDA las de passage nog als gemarkeerd. Een echte tekstwijziging (een
// spatie erbij en weer eraf) werkt dat bij, zonder ranges of selectie te verschuiven.
const refreshForScreenReaders = (range: Range) => {
  const root = range.commonAncestorContainer
  const nodes: Text[] = []
  if (root instanceof Text) nodes.push(root)
  else {
    const walker = root.ownerDocument!.createTreeWalker(
      root,
      NodeFilter.SHOW_TEXT
    )
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (range.intersectsNode(node)) nodes.push(node as Text)
    }
  }
  for (const node of nodes) {
    if (!node.isConnected) continue
    const length = node.length
    node.appendData(' ')
    node.deleteData(length, 1)
  }
}

// Verborgen tekst die de schermlezer samen met het element voorleest. Een live
// region zou door de focuswissel worden afgekapt. Weg zodra de focus weggaat.
export const focusWithNote = (
  element: HTMLElement,
  message: string,
  where: 'start' | 'end',
  expiresAfterMs?: number
) => {
  const note = element.ownerDocument.createElement('span')
  note.className = 'visually-hidden'
  note.setAttribute(PASSAGE_SKIP_ATTR, '')
  note.textContent = where === 'start' ? `${message} ` : ` ${message}`
  if (where === 'start') element.prepend(note)
  else element.append(note)
  element.focus({ preventScroll: true })
  const remove = () => note.remove()
  element.addEventListener('blur', remove, { once: true })
  if (expiresAfterMs) setTimeout(remove, expiresAfterMs)
  return remove
}

const TAB_STOPS =
  'a[href], area[href], button, input, select, textarea, iframe, summary, [tabindex], [contenteditable]'

// De zichtbare tabstops direct voor en na de passage.
export const tabStopsAround = (passage: HTMLElement) => {
  const stops = [
    ...passage.ownerDocument.querySelectorAll<HTMLElement>(TAB_STOPS),
  ].filter(
    (element) =>
      element.tabIndex >= 0 &&
      element !== passage &&
      !element.matches(':disabled') &&
      !element.closest('[inert], [hidden]') &&
      element.getClientRects().length > 0 &&
      getComputedStyle(element).visibility !== 'hidden'
  )
  const nextIndex = stops.findIndex(
    (element) =>
      !!(
        passage.compareDocumentPosition(element) &
        Node.DOCUMENT_POSITION_FOLLOWING
      )
  )
  return {
    previous: stops[nextIndex < 0 ? stops.length - 1 : nextIndex - 1],
    next: nextIndex < 0 ? undefined : stops[nextIndex],
  }
}

const outermostList = (block: HTMLElement): HTMLElement => {
  let list = block.closest<HTMLElement>('ol,ul')
  for (
    let outer = list?.parentElement?.closest<HTMLElement>('ol,ul');
    outer;
    outer = outer.parentElement?.closest<HTMLElement>('ol,ul')
  ) {
    list = outer
  }
  return list ?? block
}

export const markPassage = (
  range: Range
): {
  clear: (keepFocusable?: boolean) => void
  passage: HTMLElement | null
} => {
  const root = range.commonAncestorContainer.ownerDocument ?? document
  const blocks = [...root.querySelectorAll<HTMLElement>(BLOCKS)].filter(
    (block) =>
      range.intersectsNode(block) &&
      ![...block.querySelectorAll(BLOCKS)].some((inner) =>
        range.intersectsNode(inner)
      )
  )
  // De kantlijn van een lijstitem hangt aan de hele lijst: per item viel hij over
  // de opsommingstekens en nummers, die per lijst een andere breedte hebben.
  const margins = [...new Set(blocks.map(outermostList))]
  margins.forEach((el) => el.classList.add(PASSAGE_BLOCK_CLASS))

  for (const block of blocks) {
    for (
      let details = block.closest('details');
      details;
      details = details.parentElement?.closest('details') ?? null
    ) {
      details.open = true
    }
  }

  const highlights =
    typeof Highlight === 'function' ? globalThis.CSS?.highlights : undefined
  highlights?.set(PASSAGE_HIGHLIGHT, new Highlight(range))

  const first = blocks[0]
  const hadTabindex = first?.hasAttribute('tabindex')
  if (first && !hadTabindex) first.setAttribute('tabindex', '-1')
  first?.setAttribute(PASSAGE_FOCUS_ATTR, '')
  first?.scrollIntoView({ block: 'center' })

  const clear = (keepFocusable = false) => {
    if (highlights?.delete(PASSAGE_HIGHLIGHT)) refreshForScreenReaders(range)
    margins.forEach((el) => el.classList.remove(PASSAGE_BLOCK_CLASS))
    // De gesloten balk nam de focus mee; de passage moet hem dan nog kunnen krijgen.
    if (keepFocusable) return
    first?.removeAttribute(PASSAGE_FOCUS_ATTR)
    if (first && !hadTabindex) first.removeAttribute('tabindex')
  }
  return { clear, passage: first ?? null }
}
