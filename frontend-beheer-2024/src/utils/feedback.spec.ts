import { describe, it, expect } from 'vitest'

import { escapeHtml, linkifyFeedback } from './feedback'

// The function FormFieldWrapper used before: links URLs, passes everything else
// through as raw HTML. Kept here to show ordinary messages render the same.
const oldApplyStyling = (text: string) => {
  const pattern =
    /\b(https?:\/\/[a-zA-Z0-9\-._~:/?#[\]@!$&'()*+,;=%]+|www\.[a-zA-Z0-9\-._~:/?#[\]@!$&'()*+,;=%]+)\b/g
  return text.replace(pattern, (match) => {
    const url = match.startsWith('www.') ? `https://${match}` : match
    return `<a href="${url}" target="_blank">${match}</a>`
  })
}

const withoutRel = (html: string) =>
  html.replaceAll(' rel="noopener noreferrer"', '')

const render = (html: string) => {
  const el = document.createElement('span')
  el.innerHTML = html
  return el
}

describe('linkifyFeedback', () => {
  it.each([
    'Deze zin is te lang.',
    'Zie https://www.taaladvies.net/regel voor uitleg.',
    'Meer info op www.b1.nl.',
    'Twee links: https://a.nl/x en https://b.nl/y?q=1&r=2',
  ])('renders an ordinary message as before: %s', (message) => {
    expect(withoutRel(linkifyFeedback(message))).toBe(
      oldApplyStyling(message).replaceAll('&', '&amp;')
    )
  })

  it('keeps the link clickable and opens it safely in a new tab', () => {
    const el = render(linkifyFeedback('Zie www.b1.nl.'))
    const a = el.querySelector('a')
    expect(a?.getAttribute('href')).toBe('https://www.b1.nl')
    expect(a?.getAttribute('target')).toBe('_blank')
    expect(a?.getAttribute('rel')).toBe('noopener noreferrer')
    expect(el.textContent).toBe('Zie www.b1.nl.')
  })

  it('shows markup from the service as text instead of running it', () => {
    const payload = '<img src=x onerror="alert(1)"><script>alert(2)</script>'
    const el = render(linkifyFeedback(`Let op ${payload}`))
    expect(el.querySelector('img, script')).toBeNull()
    expect(el.textContent).toBe(`Let op ${payload}`)
  })

  it('cannot break out of the href of a generated link', () => {
    const el = render(
      linkifyFeedback('https://taal.nl"onmouseover="alert(1)"x=".')
    )
    const a = el.querySelector('a')
    expect(a?.getAttribute('onmouseover')).toBeNull()
    expect(a?.getAttribute('href')).toBe('https://taal.nl')
  })

  it('returns an empty string for a missing message', () => {
    expect(linkifyFeedback(null)).toBe('')
    expect(linkifyFeedback(undefined)).toBe('')
    expect(linkifyFeedback('')).toBe('')
  })
})

describe('escapeHtml', () => {
  it('escapes the five HTML-significant characters', () => {
    expect(escapeHtml(`<a href="x">'&'</a>`)).toBe(
      '&lt;a href=&quot;x&quot;&gt;&#39;&amp;&#39;&lt;/a&gt;'
    )
  })
})
