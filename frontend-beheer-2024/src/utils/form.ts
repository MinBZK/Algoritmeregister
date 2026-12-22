import type {
  FormFieldProperties,
  FormFieldValue,
  ListWithLinks,
  Rule,
} from '@/types/form'
import { countWithoutHTMLTags, stripHtmlTags } from '@/utils/editor'

/** A rule receives whatever the field holds; narrow before using it. */
const asText = (value: FormFieldValue): string | null =>
  typeof value === 'string' ? value : null

const isListWithLinks = (value: FormFieldValue): value is ListWithLinks[] =>
  Array.isArray(value) &&
  value.every((item) => typeof item === 'object' && item !== null)

export const listWithLinksRequiredMessage =
  'Vul zowel de verwijzing als de link in.'
export const listWithLinksUrlMessage =
  'Vul een geldige URL in die begint met https:// of http://'

const LIST_WITH_LINKS_LINK_REQUIRED_KEYS = [
  'lawful_basis_grouping',
  'source_data_grouping',
]

export const isListWithLinksLinkRequired = (key: string) =>
  LIST_WITH_LINKS_LINK_REQUIRED_KEYS.includes(key)

export function buildRulesFromProperties(
  field: FormFieldProperties,
  key: string = '',
  getData?: () => Record<string, FormFieldValue>
): Rule[] {
  const rules: Rule[] = []
  addTextAreaRule(field, rules)
  addSingleSelectRule(field, rules)
  addOptionalSelectRule(field, rules)
  addMultiSelectRule(field, rules)
  addRequiredRule(field, rules)
  addDateFormatRule(key, rules)
  addEndDateOrderRule(key, rules, getData)
  addUrlRule(key, rules)
  addContactRule(key, rules)
  addListWithLinksUrlRule(field, key, rules)
  return rules
}

const addTextAreaRule = (field: FormFieldProperties, rules: Rule[]) => {
  if (
    field.type == 'textarea' ||
    field.type == 'rich-textarea' ||
    field.type == 'name-textarea'
  ) {
    if (field.maxLength) {
      // Rule: Only maximum amount of characters allowed
      rules.push((v) => {
        return (
          countWithoutHTMLTags(asText(v)) <= field.maxLength! ||
          `Maximaal ${field.maxLength} karakters`
        )
      })
    }
  }
}

export const isValidUrl = (v: string) =>
  /^https?:\/\/([\w-]+\.)+[\w-]+(\/[\w\-./?%&=#:]*)?$/.test(v.trim())

export const getListWithLinksValidationError = (
  key: string,
  v: ListWithLinks[] | null
): boolean | string => {
  if (!v?.length) return true

  const hasMissingTitle = v.some(
    (row) => !row.title?.trim() && !!row.link?.trim()
  )
  if (hasMissingTitle) return listWithLinksRequiredMessage

  if (isListWithLinksLinkRequired(key)) {
    const hasMissingLink = v.some(
      (row) => !!row.title?.trim() && !row.link?.trim()
    )
    if (hasMissingLink) return listWithLinksRequiredMessage
  }

  const hasInvalidLink = v.some((row) => row.link && !isValidUrl(row.link))
  return !hasInvalidLink || listWithLinksUrlMessage
}

const isValidDutchPhone = (v: string): boolean => {
  const stripped = v.trim().replace(/[\s\-.]/g, '')
  let digits: string
  if (stripped.startsWith('+31')) {
    digits = '0' + stripped.slice(3)
  } else if (stripped.startsWith('0031')) {
    digits = '0' + stripped.slice(4)
  } else {
    digits = stripped
  }
  if (!/^\d+$/.test(digits)) return false
  if (/^0(800|900|906|909)/.test(digits)) {
    return digits.length === 8 || digits.length === 11
  }
  return digits.length === 10
}

const hasDotInLocalPart = (value: string): boolean => {
  const at = value.indexOf('@')
  return at !== -1 && value.slice(0, at).includes('.')
}

const isValidWorkEmail = (v: string): boolean => {
  if (!/^[\w\-.+]+@([\w-]+\.)+[\w-]{2,24}$/.test(v.trim())) return false
  if (hasDotInLocalPart(v.trim())) return false
  return true
}

const addEndDateOrderRule = (
  key: string,
  rules: Rule[],
  getData?: () => Record<string, FormFieldValue>
) => {
  if (key !== 'end_date') return
  rules.push((v) => {
    const value = asText(v)
    if (!value || !getData) return true
    const endClean = stripHtmlTags(value)
    if (!endClean || !/^\d{4}-(0[1-9]|1[0-2])$/.test(endClean)) return true
    const beginRaw = asText(getData().begin_date)
    if (!beginRaw) return true
    const beginClean = stripHtmlTags(beginRaw)
    if (!beginClean || !/^\d{4}-(0[1-9]|1[0-2])$/.test(beginClean)) return true
    return (
      endClean >= beginClean || 'Einddatum mag niet voor de begindatum liggen.'
    )
  })
}

const addDateFormatRule = (key: string, rules: Rule[]) => {
  if (!['begin_date', 'end_date'].includes(key)) return
  rules.push((v) => {
    const value = asText(v)
    if (!value) return true
    const clean = stripHtmlTags(value)
    if (!clean) return true
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(clean))
      return 'Vul een geldige datum in (JJJJ-MM), bijv. 2026-01.'
    return true
  })
}

const URL_KEYS = ['website', 'url', 'process_index_url', 'publiccode']

const addUrlRule = (key: string, rules: Rule[]) => {
  if (!URL_KEYS.includes(key)) return
  rules.push((v) => {
    const value = asText(v)
    if (!value) return true
    const clean = stripHtmlTags(value)
    if (!clean) return true
    return isValidUrl(clean) || listWithLinksUrlMessage
  })
}

const addContactRule = (key: string, rules: Rule[]) => {
  if (key !== 'contact_email') return
  rules.push((v) => {
    const value = asText(v)
    if (!value) return true
    const clean = stripHtmlTags(value)
    if (isValidUrl(clean) || isValidDutchPhone(clean)) return true
    if (isValidWorkEmail(clean)) return true
    if (hasDotInLocalPart(clean))
      return 'Persoonlijk e-mailadres is niet toegestaan.'
    return 'Vul een geldige URL, e-mailadres of telefoonnummer in (bijv. 06-12345678 of 010-1234567).'
  })
}

const addSingleSelectRule = (field: FormFieldProperties, rules: Rule[]) => {
  if (field.type == 'select') {
    // Rule: Only allowed items allowed.
    if (field.allowedItems) {
      rules.push((v) => {
        const value = asText(v)
        return (
          (value
            ? Object.values(field.allowedItems || []).includes(value)
            : true) || 'Selecteer 1 van de toegestane waardes.'
        )
      })
    }
  }
}

const addOptionalSelectRule = (field: FormFieldProperties, rules: Rule[]) => {
  if (field.type == 'multi-select' || field.type == 'optional-select') {
    // Rule: Only max items allowed
    rules.push((v) => {
      if (!v) return true
      if (!field.maxItems) return true
      if (!Array.isArray(v)) return true
      const errorMsg = `Selecteer maximaal ${field.maxItems} waardes.`
      return v.length > field.maxItems ? errorMsg : true
    })
  }
}

const addMultiSelectRule = (field: FormFieldProperties, rules: Rule[]) => {
  if (field.type == 'multi-select') {
    // Rule: only values present in *allowedItems* can be used.
    rules.push((v) => {
      if (!v) return true
      if (!field.allowedItems) return true
      const errorMsg = 'Selecteer alleen toegestane waardes.'
      const allowed = Object.values(field.allowedItems)

      if (Array.isArray(v)) {
        // Finds a value *outside* of allowedItems.
        const hasBadEntry = v.some(
          (value) => typeof value !== 'string' || !allowed.includes(value)
        )
        return hasBadEntry ? errorMsg : true
      }
      const value = asText(v)
      if (value === null) return errorMsg
      return allowed.includes(value) ? true : errorMsg
    })
  }
}

const addRequiredRule = (field: FormFieldProperties, rules: Rule[]) => {
  if (field.required) {
    rules.push((v) => !!v || 'Dit veld moet ingevuld zijn.')
  }
}

const addListWithLinksUrlRule = (
  field: FormFieldProperties,
  key: string,
  rules: Rule[]
) => {
  if (field.type !== 'list-with-links') return
  rules.push((v) =>
    getListWithLinksValidationError(key, isListWithLinks(v) ? v : null)
  )
}
