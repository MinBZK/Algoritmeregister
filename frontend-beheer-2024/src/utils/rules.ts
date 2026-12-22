export const emailRule = (value: string) => {
  if (/^[\w\-.+]+@([\w-]+\.)+[\w-]{2,24}$/.test(value)) return true
  return 'Gebruik een geldig e-mailadres, zoals naam@domein.nl'
}

export const requiredRule = (value: string) => {
  if (value) return true
  return 'Dit veld is verplicht'
}

export const nameNewNotAllowedRule = (value: string) => {
  if (value !== 'new') return true
  return 'new kan niet als technische naam gebruikt worden.'
}

export const minRequiredRule = (values: unknown[], minRequired: number) => {
  if (values.length >= minRequired) return true
  return `Er moet op z'n minst ${minRequired} zijn geselecteerd.`
}

// Validates a single https URL stored as PEditor rich-text (a <p> wrapper,
// optionally an auto-linked <a>). Allows sub-domains (www. etc.), any TLD,
// paths, query strings and fragments. Empty is allowed (optional field).
export const websiteUrlRule = (value: string | null) => {
  if (!value) return true
  const urlRegex =
    /^<p>\s*(?:<a [^>]*>)?https:\/\/(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}(?:\/[^\s<>]*)?\s*(?:<\/a>)?\s*<\/p>$/
  if (urlRegex.test(value)) return true
  return 'Voer alleen een geldige URL in zoals https://algoritmes.overheid.nl'
}
