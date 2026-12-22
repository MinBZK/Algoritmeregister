import { describe, it, expect } from 'vitest'

import { buildRulesFromProperties } from './form'
import type { FormFieldProperties, FormFieldValue } from '@/types/form'

// These rules are the client-side half of the register's field validation, and
// each one receives whatever the generated form holds -- a string, a string
// array, a list-with-links, or nothing at all. They narrow that themselves, so
// the cases below deliberately feed each rule the shapes it is not expecting as
// well as the ones it is.

const makeField = (
  over: Partial<FormFieldProperties> = {}
): FormFieldProperties => ({
  title: 'Veld',
  type: 'textarea',
  show_always: true,
  help_text: '',
  instructions: '',
  required: false,
  ...over,
})

/** Runs every rule the field produces and returns the first failure message. */
const firstError = (
  field: FormFieldProperties,
  key: string,
  value: FormFieldValue,
  getData?: () => Record<string, FormFieldValue>
): string | undefined => {
  const results = buildRulesFromProperties(field, key, getData).map((rule) =>
    rule(value)
  )
  return results.find((result) => result !== true) as string | undefined
}

describe('buildRulesFromProperties', () => {
  describe('maximum length', () => {
    const field = makeField({ type: 'rich-textarea', maxLength: 10 })

    it('counts characters without the HTML tags around them', () => {
      expect(firstError(field, 'goal', '<p>1234567890</p>')).toBeUndefined()
    })

    it('rejects text that exceeds the limit once tags are stripped', () => {
      expect(firstError(field, 'goal', '<p>12345678901</p>')).toBe(
        'Maximaal 10 karakters'
      )
    })

    it('treats a non-string value as empty instead of throwing', () => {
      expect(firstError(field, 'goal', ['a', 'b'])).toBeUndefined()
      expect(firstError(field, 'goal', null)).toBeUndefined()
    })
  })

  describe('URL fields', () => {
    const field = makeField()

    it.each(['website', 'url', 'publiccode', 'process_index_url'])(
      'accepts a valid https URL for %s',
      (key) => {
        expect(
          firstError(field, key, 'https://gemeente.nl/pagina')
        ).toBeUndefined()
      }
    )

    it('rejects a URL without a scheme', () => {
      expect(firstError(field, 'website', 'www.gemeente.nl')).toBe(
        'Vul een geldige URL in die begint met https:// of http://'
      )
    })

    it('allows an empty value, because the field is optional', () => {
      expect(firstError(field, 'website', '')).toBeUndefined()
      expect(firstError(field, 'website', null)).toBeUndefined()
    })

    it('does not apply to fields outside the URL set', () => {
      expect(firstError(field, 'goal', 'zomaar tekst')).toBeUndefined()
    })
  })

  describe('date fields', () => {
    const field = makeField()

    it('accepts the JJJJ-MM format', () => {
      expect(firstError(field, 'begin_date', '2026-01')).toBeUndefined()
    })

    it.each(['2023-1', '13-2023', '2023-99', 'geen datum'])(
      'rejects %s',
      (value) => {
        expect(firstError(field, 'begin_date', value)).toBe(
          'Vul een geldige datum in (JJJJ-MM), bijv. 2026-01.'
        )
      }
    )

    it('rejects an end date before the begin date', () => {
      const getData = () => ({ begin_date: '2024-05' })
      expect(firstError(field, 'end_date', '2023-01', getData)).toBe(
        'Einddatum mag niet voor de begindatum liggen.'
      )
    })

    it('accepts an end date on or after the begin date', () => {
      const getData = () => ({ begin_date: '2024-05' })
      expect(firstError(field, 'end_date', '2024-05', getData)).toBeUndefined()
      expect(firstError(field, 'end_date', '2025-01', getData)).toBeUndefined()
    })

    it('skips the order check when no begin date is filled in', () => {
      expect(
        firstError(field, 'end_date', '2023-01', () => ({ begin_date: null }))
      ).toBeUndefined()
    })

    it('skips the order check when the begin date is not text', () => {
      expect(
        firstError(field, 'end_date', '2023-01', () => ({
          begin_date: [{ title: 'x', link: null }],
        }))
      ).toBeUndefined()
    })
  })

  describe('contact details', () => {
    const field = makeField()
    const message =
      'Vul een geldige URL, e-mailadres of telefoonnummer in (bijv. 06-12345678 of 010-1234567).'

    it.each([
      'algoritmes@gemeente.nl',
      'https://gemeente.nl/contact',
      '010-1234567',
      '06-12345678',
      '+31 6 12345678',
    ])('accepts %s', (value) => {
      expect(firstError(field, 'contact_email', value)).toBeUndefined()
    })

    it('rejects a personal e-mail address by name', () => {
      expect(firstError(field, 'contact_email', 'jan.jansen@gemeente.nl')).toBe(
        'Persoonlijk e-mailadres is niet toegestaan.'
      )
    })

    it('rejects something that is neither mail, URL nor phone number', () => {
      expect(firstError(field, 'contact_email', 'aap')).toBe(message)
    })
  })

  describe('single select', () => {
    const field = makeField({
      type: 'select',
      allowedItems: ['In gebruik', 'Buiten gebruik'],
    })

    it('accepts a permitted value', () => {
      expect(firstError(field, 'status', 'In gebruik')).toBeUndefined()
    })

    it('rejects a value outside the list', () => {
      expect(firstError(field, 'status', 'Iets anders')).toBe(
        'Selecteer 1 van de toegestane waardes.'
      )
    })

    it('allows an empty value', () => {
      expect(firstError(field, 'status', null)).toBeUndefined()
    })
  })

  describe('multi select', () => {
    const field = makeField({
      type: 'multi-select',
      allowedItems: ['Verkeer', 'Zorg en gezondheid'],
    })
    const message = 'Selecteer alleen toegestane waardes.'

    it('accepts an array of permitted values', () => {
      expect(firstError(field, 'category', ['Verkeer'])).toBeUndefined()
    })

    it('rejects an array containing a value outside the list', () => {
      expect(firstError(field, 'category', ['Verkeer', 'Onzin'])).toBe(message)
    })

    it('rejects an array holding something that is not a string', () => {
      expect(firstError(field, 'category', [1] as unknown as string[])).toBe(
        message
      )
    })

    // Regression: the rule used to find the offending entry with `.find()` and
    // then test it for truthiness, so a disallowed entry that was itself falsy
    // ('' , 0, null) read as "nothing wrong" and passed. `.some()` fixes that.
    it.each([[['']], [['Verkeer', '']], [[0]], [[null]]])(
      'rejects %j, where the disallowed entry is falsy',
      (value) => {
        expect(
          firstError(field, 'category', value as unknown as string[])
        ).toBe(message)
      }
    )

    // Vuetify hands back a bare string when the select is not in multiple mode.
    it('accepts a single permitted value passed as a plain string', () => {
      expect(firstError(field, 'category', 'Verkeer')).toBeUndefined()
    })

    it('rejects a single value outside the list', () => {
      expect(firstError(field, 'category', 'Onzin')).toBe(message)
    })

    it('rejects a truthy value that is neither array nor string', () => {
      expect(firstError(field, 'category', 42)).toBe(message)
    })

    it('enforces maxItems when the schema sets one', () => {
      const capped = makeField({
        type: 'multi-select',
        allowedItems: ['Verkeer', 'Zorg en gezondheid'],
        maxItems: 1,
      })
      expect(
        firstError(capped, 'category', ['Verkeer', 'Zorg en gezondheid'])
      ).toBe('Selecteer maximaal 1 waardes.')
    })
  })

  describe('required fields', () => {
    const field = makeField({ required: true })

    it('rejects an empty value', () => {
      expect(firstError(field, 'name', '')).toBe('Dit veld moet ingevuld zijn.')
      expect(firstError(field, 'name', null)).toBe(
        'Dit veld moet ingevuld zijn.'
      )
    })

    it('accepts a filled value', () => {
      expect(firstError(field, 'name', 'Een naam')).toBeUndefined()
    })
  })

  describe('list with links', () => {
    const field = makeField({ type: 'list-with-links' })

    it('accepts a row with both a title and a valid link', () => {
      expect(
        firstError(field, 'lawful_basis_grouping', [
          { title: 'Wet X', link: 'https://wetten.nl/x' },
        ])
      ).toBeUndefined()
    })

    it('rejects a row that misses its link where the link is required', () => {
      expect(
        firstError(field, 'lawful_basis_grouping', [
          { title: 'Wet X', link: '' },
        ])
      ).toBe('Vul zowel de verwijzing als de link in.')
    })

    it('rejects a row whose link is not a URL', () => {
      expect(
        firstError(field, 'lawful_basis_grouping', [
          { title: 'Wet X', link: 'niet-een-url' },
        ])
      ).toBe('Vul een geldige URL in die begint met https:// of http://')
    })

    it('rejects a link without a title', () => {
      expect(
        firstError(field, 'lawful_basis_grouping', [
          { title: '', link: 'https://wetten.nl/x' },
        ])
      ).toBe('Vul zowel de verwijzing als de link in.')
    })

    it('accepts an empty list', () => {
      expect(firstError(field, 'lawful_basis_grouping', [])).toBeUndefined()
    })

    it('treats a non-list value as empty instead of throwing', () => {
      expect(
        firstError(field, 'lawful_basis_grouping', 'zomaar tekst')
      ).toBeUndefined()
    })
  })
})
