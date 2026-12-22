// C3PO rule messages come from an external service and are shown with v-html,
// only so that URLs in them become clickable. Everything else is escaped, so the
// only markup that reaches the page is the <a> built here.

const URL_PATTERN =
  /\b(https?:\/\/[a-zA-Z0-9\-._~:/?#[\]@!$&'()*+,;=%]+|www\.[a-zA-Z0-9\-._~:/?#[\]@!$&'()*+,;=%]+)\b/g

export const escapeHtml = (text: string): string =>
  text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')

export const linkifyFeedback = (text: string | null | undefined): string => {
  if (!text) {
    return ''
  }

  let html = ''
  let last = 0
  for (const match of text.matchAll(URL_PATTERN)) {
    const urlPart = match[0]
    const start = match.index ?? 0
    const href = urlPart.startsWith('www.') ? `https://${urlPart}` : urlPart
    html +=
      escapeHtml(text.slice(last, start)) +
      `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">` +
      `${escapeHtml(urlPart)}</a>`
    last = start + urlPart.length
  }
  return html + escapeHtml(text.slice(last))
}
