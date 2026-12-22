import { describe, it, expect } from 'vitest'
import { buildRulesFromProperties } from '@/utils/form'

// Helper: build a field, run the rules against a value, and return the first
// failure message (or `true` if every rule passes).
const runRules = (
  field: Parameters<typeof buildRulesFromProperties>[0],
  value: unknown,
  key: string = ''
) => {
  const rules = buildRulesFromProperties(field, key)
  for (const rule of rules) {
    const result = rule(value)
    if (result !== true) return result
  }
  return true
}

describe('buildRulesFromProperties — textarea maxLength', () => {
  const field = { type: 'textarea', maxLength: 5 } as never

  it('passes when the trimmed text-only length is at or below maxLength', () => {
    expect(runRules(field, 'hello')).toBe(true)
    expect(runRules(field, '<b>hello</b>')).toBe(true) // HTML tags stripped
  })

  it('fails when the trimmed text-only length exceeds maxLength', () => {
    expect(runRules(field, 'too-long')).toBe('Maximaal 5 karakters')
  })

  it('skips the rule when maxLength is not set', () => {
    const rules = buildRulesFromProperties({ type: 'textarea' } as never)
    expect(rules).toHaveLength(0)
  })
})

describe('buildRulesFromProperties — select allowedItems', () => {
  const field = {
    type: 'select',
    allowedItems: ['nl', 'en', 'fy'],
  } as never

  it('passes when value is in allowedItems', () => {
    expect(runRules(field, 'nl')).toBe(true)
  })

  it('passes when value is null/empty (handled by required rule separately)', () => {
    expect(runRules(field, null)).toBe(true)
  })

  it('fails when value is not in allowedItems', () => {
    expect(runRules(field, 'de')).toBe('Selecteer 1 van de toegestane waardes.')
  })
})

describe('buildRulesFromProperties — multi-select maxItems + allowedItems', () => {
  const field = {
    type: 'multi-select',
    allowedItems: ['a', 'b', 'c'],
    maxItems: 2,
  } as never

  it('passes when array length is within maxItems and values are allowed', () => {
    expect(runRules(field, ['a', 'b'])).toBe(true)
  })

  it('fails when array length exceeds maxItems', () => {
    expect(runRules(field, ['a', 'b', 'c'])).toBe(
      'Selecteer maximaal 2 waardes.'
    )
  })

  it('fails when any value is outside allowedItems', () => {
    expect(runRules(field, ['a', 'z'])).toBe(
      'Selecteer alleen toegestane waardes.'
    )
  })

  it('passes when value is null', () => {
    expect(runRules(field, null)).toBe(true)
  })
})

describe('buildRulesFromProperties — required', () => {
  it('rejects empty values when required', () => {
    expect(runRules({ type: 'textarea', required: true } as never, '')).toBe(
      'Dit veld moet ingevuld zijn.'
    )
    expect(runRules({ type: 'textarea', required: true } as never, null)).toBe(
      'Dit veld moet ingevuld zijn.'
    )
  })

  it('accepts non-empty values when required', () => {
    expect(runRules({ type: 'textarea', required: true } as never, 'x')).toBe(
      true
    )
  })

  it('does not add a required rule when field.required is false', () => {
    const rules = buildRulesFromProperties({
      type: 'textarea',
      required: false,
    } as never)
    // Should not contain the required-rule error message for empty input.
    const results = rules.map((r) => r(''))
    expect(results).not.toContain('Dit veld moet ingevuld zijn.')
  })
})

describe('buildRulesFromProperties — no-personal-email rule', () => {
  const field = {
    type: 'textarea',
    title: 'Contactgegevens',
  } as never

  it('passes for a generic role-based contact line', () => {
    expect(runRules(field, 'contact@example.test', 'contact_email')).toBe(true)
  })

  it('rejects a personal-looking email (dot before @)', () => {
    expect(runRules(field, 'first.last@example.test', 'contact_email')).toBe(
      'Persoonlijk e-mailadres is niet toegestaan.'
    )
  })

  it('strips HTML before checking', () => {
    expect(
      runRules(field, '<p>first.last@example.test</p>', 'contact_email')
    ).toBe('Persoonlijk e-mailadres is niet toegestaan.')
  })

  it('passes for empty / null', () => {
    expect(runRules(field, '', 'contact_email')).toBe(true)
    expect(runRules(field, null, 'contact_email')).toBe(true)
  })

  it('does not apply the rule to fields with other titles', () => {
    const rules = buildRulesFromProperties({
      type: 'textarea',
      title: 'Some other field',
    } as never)
    // first.last@... should not trigger the personal-email rule here.
    const result = rules.find((r) => r('first.last@x.test') !== true)?.(
      'first.last@x.test'
    )
    expect(result).not.toBe('Persoonlijk e-mailadres is niet toegestaan.')
  })
})

describe('buildRulesFromProperties — list-with-links', () => {
  const field = {
    type: 'list-with-links',
    title: 'Verwijzingen wettelijke basis',
  } as never

  it('rejects a row where only the left column is filled', () => {
    expect(
      runRules(field, [{ title: 'WOO', link: null }], 'lawful_basis_grouping')
    ).toBe('Vul zowel de verwijzing als de link in.')
  })

  it('rejects a row where only the right column is filled', () => {
    expect(
      runRules(
        field,
        [{ title: null, link: 'https://example.test' }],
        'lawful_basis_grouping'
      )
    ).toBe('Vul zowel de verwijzing als de link in.')
  })

  it('rejects an invalid link when both columns are filled', () => {
    expect(
      runRules(
        field,
        [{ title: 'WOO', link: 'not-a-url' }],
        'lawful_basis_grouping'
      )
    ).toBe('Vul een geldige URL in die begint met https:// of http://')
  })

  it('passes when both columns are filled with a valid URL', () => {
    expect(
      runRules(
        field,
        [{ title: 'WOO', link: 'https://wetten.overheid.nl' }],
        'lawful_basis_grouping'
      )
    ).toBe(true)
  })

  it('allows impacttoetsen rows without a link', () => {
    expect(
      runRules(
        { type: 'list-with-links', title: 'Impacttoetsen' } as never,
        [{ title: 'DPIA', link: null }],
        'impacttoetsen_grouping'
      )
    ).toBe(true)
  })

  it('still rejects impacttoetsen rows with a link but no title', () => {
    expect(
      runRules(
        { type: 'list-with-links', title: 'Impacttoetsen' } as never,
        [{ title: null, link: 'https://example.test' }],
        'impacttoetsen_grouping'
      )
    ).toBe('Vul zowel de verwijzing als de link in.')
  })

  it('still rejects invalid impacttoetsen links when a link is present', () => {
    expect(
      runRules(
        { type: 'list-with-links', title: 'Impacttoetsen' } as never,
        [{ title: 'DPIA', link: 'not-a-url' }],
        'impacttoetsen_grouping'
      )
    ).toBe('Vul een geldige URL in die begint met https:// of http://')
  })
})

describe('buildRulesFromProperties — date format (begin_date / end_date)', () => {
  const field = { type: 'textarea' } as never

  it('passes for a valid JJJJ-MM date', () => {
    expect(runRules(field, '2026-01', 'begin_date')).toBe(true)
    expect(runRules(field, '2026-12', 'end_date')).toBe(true)
  })

  it('rejects month 13', () => {
    expect(runRules(field, '2026-13', 'begin_date')).toBe(
      'Vul een geldige datum in (JJJJ-MM), bijv. 2026-01.'
    )
  })

  it('rejects month 00', () => {
    expect(runRules(field, '2026-00', 'end_date')).toBe(
      'Vul een geldige datum in (JJJJ-MM), bijv. 2026-01.'
    )
  })

  it('passes for null / empty (optional field)', () => {
    expect(runRules(field, null, 'begin_date')).toBe(true)
    expect(runRules(field, '', 'end_date')).toBe(true)
  })

  it('does not apply date rule to unrelated fields', () => {
    expect(runRules(field, '2026-13', 'description')).toBe(true)
  })
})

describe('buildRulesFromProperties — end_date must not precede begin_date', () => {
  const field = { type: 'textarea' } as never

  it('passes when end_date is after begin_date', () => {
    const rules = buildRulesFromProperties(field, 'end_date', () => ({
      begin_date: '2026-01',
    }))
    expect(rules.some((r) => r('2026-06') !== true)).toBe(false)
  })

  it('rejects when end_date is before begin_date', () => {
    const rules = buildRulesFromProperties(field, 'end_date', () => ({
      begin_date: '2026-06',
    }))
    const results = rules.map((r) => r('2026-01'))
    expect(results).toContain('Einddatum mag niet voor de begindatum liggen.')
  })

  it('passes when end_date equals begin_date', () => {
    const rules = buildRulesFromProperties(field, 'end_date', () => ({
      begin_date: '2026-06',
    }))
    expect(rules.some((r) => r('2026-06') !== true)).toBe(false)
  })

  it('passes when end_date is null (algorithm still active)', () => {
    const rules = buildRulesFromProperties(field, 'end_date', () => ({
      begin_date: '2026-01',
    }))
    expect(rules.some((r) => r(null) !== true)).toBe(false)
  })

  it('passes when begin_date is not set', () => {
    const rules = buildRulesFromProperties(field, 'end_date', () => ({}))
    expect(rules.some((r) => r('2025-12') !== true)).toBe(false)
  })
})

describe('buildRulesFromProperties — URL fields (website / url / process_index_url / publiccode)', () => {
  const field = { type: 'textarea' } as never

  it('passes for a valid https URL', () => {
    expect(runRules(field, 'https://example.nl', 'website')).toBe(true)
    expect(runRules(field, 'http://example.nl/path', 'url')).toBe(true)
    expect(
      runRules(
        field,
        'https://eur-lex.europa.eu/legal-content/NL/TXT/HTML/?uri=CELEX:31995L0046',
        'website'
      )
    ).toBe(true)
  })

  it('rejects an invalid URL', () => {
    expect(runRules(field, 'not-a-url', 'website')).toBe(
      'Vul een geldige URL in die begint met https:// of http://'
    )
  })

  it('passes for null / empty (optional field)', () => {
    expect(runRules(field, null, 'website')).toBe(true)
    expect(runRules(field, '', 'url')).toBe(true)
  })

  it('does not apply URL rule to unrelated fields', () => {
    expect(runRules(field, 'not-a-url', 'description')).toBe(true)
  })
})

describe('buildRulesFromProperties — contact_email URL and phone variants', () => {
  const field = { type: 'textarea', title: 'Contactgegevens' } as never

  it('passes for a valid URL as contact info', () => {
    expect(runRules(field, 'https://contact.example.nl', 'contact_email')).toBe(
      true
    )
  })

  it('passes for a Dutch phone number', () => {
    expect(runRules(field, '06-12345678', 'contact_email')).toBe(true)
    expect(runRules(field, '+31 6 12345678', 'contact_email')).toBe(true)
  })

  it('rejects an unrecognised value', () => {
    expect(runRules(field, 'not valid at all', 'contact_email')).toBe(
      'Vul een geldige URL, e-mailadres of telefoonnummer in (bijv. 06-12345678 of 010-1234567).'
    )
  })
})
