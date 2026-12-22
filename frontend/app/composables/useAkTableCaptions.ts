const HEADING_OR_TABLE_RE =
  /<h[23]\b[^>]*>([\s\S]*?)<\/h[23]>|<table\b((?:[^>]*))>/g
const TAG_RE = /<[^>]{1,10000}>/g
const FALLBACK_CAPTION = 'Tabel'

export const addMissingTableCaptions = (html: string): string => {
  let lastHeadingText = ''
  let result = ''
  let cursor = 0

  for (const match of html.matchAll(HEADING_OR_TABLE_RE)) {
    const [full, headingInner, tableAttrs] = match
    const index = match.index ?? 0
    result += html.slice(cursor, index)

    if (headingInner !== undefined) {
      lastHeadingText = headingInner.replace(TAG_RE, '').trim()
      result += full
    } else {
      const caption = lastHeadingText || FALLBACK_CAPTION
      result += `<table${tableAttrs ?? ''}><caption class="visually-hidden">${caption}</caption>`
    }
    cursor = index + full.length
  }
  result += html.slice(cursor)

  return result
}
