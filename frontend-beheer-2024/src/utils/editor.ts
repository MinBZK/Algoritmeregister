import WProofreaderSDK from '@webspellchecker/wproofreader-sdk-js'

export const stripHtmlTags = (fieldValue: string | null): string => {
  if (!fieldValue) return ''
  const doc = new DOMParser().parseFromString(fieldValue, 'text/html')
  return (doc.documentElement.textContent || '').trim()
}

export const countWithoutHTMLTags = (fieldValue: string | null) => {
  return stripHtmlTags(fieldValue).length
}

export function toRichTextFormat(htmlTags: string[]) {
  const allowedFormatsSet = new Set<string>()
  htmlTags.forEach((tag: string) => {
    if (tag in htmlTagFormatMap) {
      const format = htmlTagFormatMap[tag]
      allowedFormatsSet.add(
        JSON.stringify({
          class: format.class,
          type: format.type,
        })
      )
    }
  })
  return Array.from(allowedFormatsSet, (text) => JSON.parse(text))
}

export interface Format {
  class: string
  type: string
}

const htmlTagFormatMap: Record<string, Format> = {
  em: { class: 'italic', type: '' },
  i: { class: 'italic', type: '' },
  strong: { class: 'bold', type: '' },
  b: { class: 'bold', type: '' },
  ul: { class: 'list', type: 'bullet' },
  ol: { class: 'list', type: 'ordered' },
}

/** The slice of the WProofreader instance this app uses; the SDK ships no types. */
export interface SpellcheckInstance {
  destroy: () => void
}

export const initSpellchecker = (
  editorElement: HTMLElement,
  apiUrl: string,
  authToken: string
): Promise<SpellcheckInstance> => {
  const url = new URL(apiUrl)
  return WProofreaderSDK.init({
    container: editorElement,
    autoDestroy: true,
    autocorrect: false,
    autocomplete: true,
    disableOptionsStorage: ['autocorrect'],
    enforceAI: false,
    serviceId: authToken,
    serviceProtocol: url.protocol.replace(':', ''),
    servicePort: url.port,
    serviceHost: url.hostname,
    servicePath: 'spellcheck/',
    lang: 'nl_NL',
    theme: 'default',
    localization: 'nl',
    enableBadgeButton: true,
    globalBadge: false,
    enableLanguagesInBadgeButton: false,
    actionItems: ['ignoreAll'],
    settingsSections: [],
  })
}

export function sanitizeHtmlForQuill(html: string): string {
  if (!html) return ''

  // Remove outer <div> wrapper
  let cleaned = html.replace(/^<div[^>]*>/, '').replace(/<\/div>$/, '')

  // Remove any remaining unwanted wrapper divs
  cleaned = cleaned.replace(/<div[^>]*>/g, '').replace(/<\/div>/g, '')

  return cleaned
}
