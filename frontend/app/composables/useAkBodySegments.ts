export type AkListBlockScope =
  | { kind: 'taxonomy'; taxonomyType: string; value: string }
  | { kind: 'relation'; targetPath: string }

export type AkListBlockConfig = {
  pageType: string
  hiddenColumns: string[]
  scope?: AkListBlockScope
  // Absent on every table the importer created: filters then default to on
  // and export to the page's own allow_excel_export.
  filters?: boolean
  export?: boolean
}

export type AkRelatedBlockConfig = {
  relationType: string
}

export type AkHtmlSegment = { type: 'html'; html: string }

export type AkBlockSegment =
  | { type: 'list-block'; config: AkListBlockConfig }
  | { type: 'related-block'; config: AkRelatedBlockConfig }
  | { type: 'tags-block'; variant: 'default' | 'ai-act' }
  | { type: 'glossary-block' }

export type AkExpanderSegment = {
  type: 'expander'
  className: string
  open: boolean
  summary: string
  children: (AkHtmlSegment | AkBlockSegment)[]
}

export type AkBodySegment = AkHtmlSegment | AkBlockSegment | AkExpanderSegment

// Matches the placeholder <div>s replace_list_and_tag_macros() (backend
// ETL importer) bakes into body_html in place of the original
// list_*/tags* HTML-comment macros -- see that function's own docstring
// for why the scope is already-resolved data, not raw macro syntax.
// Markdown wraps a placeholder in <p>…</p>; that pair is consumed with it.
const PLACEHOLDER_RE =
  /(?:<p>\s*)?<div class="ak-(list-block|related-block|tags-block|glossary-block)"([^>]*)>\s*<\/div>(?:\s*<\/p>)?/g
const HAS_PLACEHOLDER_RE =
  /<div class="ak-(?:list-block|related-block|tags-block|glossary-block)"/
// A non-nested <details> (pymdownx `??? expander`). Cutting the body at a
// placeholder inside it would leave the <details> empty and the table below it.
const DETAILS_RE =
  /<details([^>]*)>\s*<summary>([\s\S]*?)<\/summary>((?:(?!<\/?details)[\s\S])*?)<\/details>/g
const CLASS_ATTR_RE = /class="([^"]*)"/
const OPEN_ATTR_RE = /\sopen(?:[\s=]|$)/
const DATA_CONFIG_RE = /data-config='([^']*)'/
const DATA_VARIANT_RE = /data-variant="([^"]*)"/

// Pure string extraction (no DOMParser), same reasoning as useAkToc.ts:
// works identically during Nuxt SSR and after hydration, no
// hydration-mismatch risk. Vue cannot mount a live component inside
// v-html content, so [...path].vue renders this segment list with a
// v-for instead of a single v-html -- the only way to show an
// interactive table *in the middle of* the surrounding prose (unlike
// grid-cards/AkChildCards.vue, which always sits at the end of the page).
export const splitAkBodySegments = (html: string): AkBodySegment[] => {
  const segments: AkBodySegment[] = []
  let lastIndex = 0

  for (const match of html.matchAll(DETAILS_RE)) {
    const inner = match[3] ?? ''
    if (!HAS_PLACEHOLDER_RE.test(inner)) continue

    const start = match.index ?? 0
    segments.push(...splitPlaceholders(html.slice(lastIndex, start)))
    lastIndex = start + match[0].length

    const attrs = match[1] ?? ''
    segments.push({
      type: 'expander',
      className: CLASS_ATTR_RE.exec(attrs)?.[1] ?? '',
      open: OPEN_ATTR_RE.test(attrs),
      summary: match[2] ?? '',
      children: splitPlaceholders(inner),
    })
  }

  segments.push(...splitPlaceholders(html.slice(lastIndex)))
  return segments
}

function splitPlaceholders(html: string): (AkHtmlSegment | AkBlockSegment)[] {
  const segments: (AkHtmlSegment | AkBlockSegment)[] = []
  let lastIndex = 0

  const pushHtml = (part: string) => {
    if (part.trim()) segments.push({ type: 'html', html: part })
  }

  for (const match of html.matchAll(PLACEHOLDER_RE)) {
    const kind = match[1]
    const attrs = match[2] ?? ''
    const start = match.index ?? 0

    pushHtml(html.slice(lastIndex, start))
    lastIndex = start + match[0].length

    const segment = parsePlaceholderSegment(kind, attrs)
    if (segment) segments.push(segment)
  }

  pushHtml(html.slice(lastIndex))
  return segments
}

function parsePlaceholderSegment(
  kind: string | undefined,
  attrs: string
): AkBlockSegment | null {
  if (kind === 'list-block') {
    const config = parseJsonAttr<AkListBlockConfig>(attrs)
    return config ? { type: 'list-block', config } : null
  }
  if (kind === 'related-block') {
    const config = parseJsonAttr<AkRelatedBlockConfig>(attrs)
    return config ? { type: 'related-block', config } : null
  }
  if (kind === 'glossary-block') return { type: 'glossary-block' }
  // tags-block
  const variantMatch = DATA_VARIANT_RE.exec(attrs)
  const variant = variantMatch?.[1] === 'ai-act' ? 'ai-act' : 'default'
  return { type: 'tags-block', variant }
}

function parseJsonAttr<T>(attrs: string): T | null {
  const match = DATA_CONFIG_RE.exec(attrs)
  const json = match?.[1]
  if (json === undefined) return null
  try {
    return JSON.parse(json) as T
  } catch {
    return null
  }
}
