import { describe, it, expect } from 'vitest'
import {
  emailRule,
  requiredRule,
  nameNewNotAllowedRule,
  minRequiredRule,
  websiteUrlRule,
} from '@/utils/rules'

describe('emailRule', () => {
  it('accepts a well-formed email', () => {
    expect(emailRule('contact@example.nl')).toBe(true)
    expect(emailRule('first.last@sub.domain.test')).toBe(true)
  })

  it('accepts "+" in the local part (plus-aliasing, e.g. for Gmail)', () => {
    expect(emailRule('user+tag@example.test')).toBe(true)
  })

  it('accepts long TLDs (.museum, .example, etc.)', () => {
    expect(emailRule('me@my.museum')).toBe(true)
    expect(emailRule('me@x.example')).toBe(true)
  })

  it('rejects a string without "@"', () => {
    expect(emailRule('no-at-sign')).toMatch(/geldig e-mailadres/)
  })

  it('rejects a string with "@" but no TLD', () => {
    expect(emailRule('foo@bar')).toMatch(/geldig e-mailadres/)
  })

  it('rejects an empty string', () => {
    expect(emailRule('')).toMatch(/geldig e-mailadres/)
  })
})

describe('requiredRule', () => {
  it('accepts any truthy string', () => {
    expect(requiredRule('x')).toBe(true)
  })

  it('rejects an empty string', () => {
    expect(requiredRule('')).toBe('Dit veld is verplicht')
  })

  it('rejects null', () => {
    expect(requiredRule(null as never)).toBe('Dit veld is verplicht')
  })
})

describe('nameNewNotAllowedRule', () => {
  it('accepts any name that is not "new"', () => {
    expect(nameNewNotAllowedRule('new-algorithm')).toBe(true)
    expect(nameNewNotAllowedRule('algorithm')).toBe(true)
  })

  it('rejects exactly "new" (the reserved keyword for the create-new route)', () => {
    expect(nameNewNotAllowedRule('new')).toMatch(/technische naam/)
  })
})

describe('minRequiredRule', () => {
  it('accepts when length meets the minimum', () => {
    expect(minRequiredRule(['a', 'b', 'c'], 2)).toBe(true)
    expect(minRequiredRule(['a', 'b'], 2)).toBe(true)
  })

  it('rejects when length is below the minimum', () => {
    expect(minRequiredRule(['a'], 2)).toBe(`Er moet op z'n minst 2 zijn geselecteerd.`)
  })

  it('rejects an empty array against any positive minimum', () => {
    expect(minRequiredRule([], 1)).toMatch(/op z'n minst/)
  })
})

describe('websiteUrlRule', () => {
  it('accepts a plain https URL', () => {
    expect(websiteUrlRule('<p>https://algoritmes.overheid.nl</p>')).toBe(true)
  })

  it('accepts www. and multi-level sub-domains', () => {
    expect(websiteUrlRule('<p>https://www.algoritmes.overheid.nl</p>')).toBe(true)
    expect(websiteUrlRule('<p>https://sub.deep.overheid.nl</p>')).toBe(true)
  })

  it('accepts paths, query strings, fragments and underscores', () => {
    expect(
      websiteUrlRule('<p>https://overheid.nl/a/b_c?q=1&x=2#frag</p>')
    ).toBe(true)
  })

  it('accepts an auto-linked <a> wrapper and trailing whitespace', () => {
    expect(
      websiteUrlRule(
        '<p><a target="_blank" href="https://overheid.nl">https://overheid.nl</a></p>'
      )
    ).toBe(true)
    expect(websiteUrlRule('<p>https://overheid.nl </p>')).toBe(true)
  })

  it('treats empty/null as valid (optional field)', () => {
    expect(websiteUrlRule('')).toBe(true)
    expect(websiteUrlRule(null)).toBe(true)
  })

  it('rejects non-URLs, http://, and other protocols', () => {
    expect(websiteUrlRule('<p>geen url</p>')).toMatch(/geldige URL/)
    expect(websiteUrlRule('<p>http://overheid.nl</p>')).toMatch(/geldige URL/)
    expect(websiteUrlRule('<p>ftp://overheid.nl</p>')).toMatch(/geldige URL/)
    expect(websiteUrlRule('<p>https://nodot</p>')).toMatch(/geldige URL/)
  })
})
