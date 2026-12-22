import { describe, it, expect } from 'vitest'

import {
  slugify,
  algoritmePath,
  algoritmeLink,
  organisatiePath,
  organisatieLink,
} from '../../../app/utils/canonical-path'

/**
 * These helpers exist to let a link skip the route middleware's 302. That only
 * works while the path they build is byte-identical to the one
 * app/middleware/redirect.global.ts would redirect to:
 *
 *   with ancestors : /algoritme/{hierarchy_path}/{org_id}/{lars}/{slugify(name)}
 *   without        : /algoritme/{org_id}/{lars}/{slugify(name)}
 *
 * Nothing else checks that invariant. TypeScript cannot: types/algoritme.ts
 * declares `[key: string]: null | string | string[]` on Algoritme, so any
 * property access type-checks, including one the endpoint never sent.
 */
describe('slugify', () => {
  it('lowercases and hyphenates', () => {
    expect(slugify('Stair Assist')).toBe('stair-assist')
  })

  it('strips characters the middleware strips', () => {
    expect(slugify('DefGPT (v2)')).toBe('defgpt-v2')
    // Removing "&" leaves the two spaces that surrounded it, and the
    // double-space rule collapses them -- one hyphen, not two.
    expect(slugify('Rekenen & Beslissen')).toBe('rekenen-beslissen')
  })

  it('collapses the double space that would otherwise become --', () => {
    expect(slugify('PRIMA  Verrijken')).toBe('prima-verrijken')
  })

  it('drops trailing hyphens left by trailing punctuation', () => {
    expect(slugify('Toeslagen!')).toBe('toeslagen')
    expect(slugify('Model 2.0 ')).toBe('model-20')
  })

  it('returns empty for a name with nothing slug-worthy', () => {
    expect(slugify('!!!')).toBe('')
  })
})

describe('algoritmePath', () => {
  it('puts ancestors before the org id', () => {
    expect(
      algoritmePath({
        lars: '49164611',
        org_id: '117418',
        name: 'Berekenen kinderopvangtoeslag',
        hierarchy_path: 'mnre1090',
      })
    ).toBe('/algoritme/mnre1090/117418/49164611/berekenen-kinderopvangtoeslag')
  })

  it('omits the prefix for a root organisation', () => {
    expect(
      algoritmePath({
        lars: '62595764',
        org_id: 'gm0363',
        name: 'Stair Assist',
        hierarchy_path: '',
      })
    ).toBe('/algoritme/gm0363/62595764/stair-assist')
  })

  it('keeps a multi-level hierarchy intact', () => {
    expect(
      algoritmePath({
        lars: '1',
        org_id: 'c',
        name: 'X',
        hierarchy_path: 'a/b',
      })
    ).toBe('/algoritme/a/b/c/1/x')
  })
})

describe('algoritmeLink', () => {
  it('builds the canonical path when the payload resolved the hierarchy', () => {
    expect(
      algoritmeLink({
        lars: '49164611',
        org_id: '117418',
        name: 'Berekenen kinderopvangtoeslag',
        hierarchy_path: 'mnre1090',
      })
    ).toBe('/algoritme/mnre1090/117418/49164611/berekenen-kinderopvangtoeslag')
  })

  it('treats "" as resolved-and-rootless, not as unknown', () => {
    expect(
      algoritmeLink({
        lars: '62595764',
        org_id: 'gm0363',
        name: 'Stair Assist',
        hierarchy_path: '',
      })
    ).toBe('/algoritme/gm0363/62595764/stair-assist')
  })

  /**
   * The regression this suite exists for. AlgoritmeVersionQuery is served by
   * three endpoints and only the search one resolves hierarchy_path. While the
   * field defaulted to "" the other two looked rootless, so a child org's
   * algorithm got /algoritme/{org_id}/{lars}/{slug} -- which renders 200, never
   * redirects and carries no rel=canonical, making it a second indexable URL.
   * Unresolved must degrade to the short form and let the middleware redirect.
   */
  it('falls back to the short form when hierarchy_path was not resolved', () => {
    for (const unresolved of [undefined, null]) {
      expect(
        algoritmeLink({
          lars: '49164611',
          org_id: '117418',
          name: 'Berekenen kinderopvangtoeslag',
          hierarchy_path: unresolved,
        })
      ).toBe('/algoritme/49164611')
    }
  })

  it('falls back when org_id or name is missing', () => {
    expect(algoritmeLink({ lars: '123', hierarchy_path: '' })).toBe(
      '/algoritme/123'
    )
    expect(
      algoritmeLink({ lars: '123', org_id: 'gm0363', hierarchy_path: '' })
    ).toBe('/algoritme/123')
  })

  it('never emits a partial path for a template row that has no lars', () => {
    expect(algoritmeLink({ name: 'Sjabloon', org_id: 'gm0363' })).toBe(
      '/algoritme/'
    )
  })
})

/**
 * Organisations canonicalise differently from algorithms, and the difference is
 * the whole point: with ancestors the slug is slugify(name), without them it is
 * the organisation's own `code`. They are not interchangeable — gm1900's code
 * keeps its accents where slugify strips them — so `code` must come from the
 * payload and cannot be derived.
 */
describe('organisatiePath', () => {
  it('uses the code when the organisation has no ancestors', () => {
    expect(
      organisatiePath({
        org_id: 'gm1900',
        code: 'gemeente-súdwest-fryslân',
        name: 'Gemeente Súdwest-Fryslân',
        hierarchy_path: '',
      })
    ).toBe('/organisatie/gm1900/gemeente-súdwest-fryslân')
  })

  it('uses the slugified name when it does have ancestors', () => {
    expect(
      organisatiePath({
        org_id: '117418',
        code: 'dienst-toeslagen',
        name: 'Dienst Toeslagen',
        hierarchy_path: 'mnre1090',
      })
    ).toBe('/organisatie/mnre1090/117418/dienst-toeslagen')
  })

  it('does not substitute the slug for the code — they differ', () => {
    // mnre1090: code 'ministerie-fin' vs slugify(name) 'ministerie-van-financin'
    expect(
      organisatiePath({
        org_id: 'mnre1090',
        code: 'ministerie-fin',
        name: 'Ministerie van Financiën',
        hierarchy_path: '',
      })
    ).toBe('/organisatie/mnre1090/ministerie-fin')
  })
})

describe('organisatieLink', () => {
  it('falls back to the short form when hierarchy_path was not resolved', () => {
    expect(
      organisatieLink({
        org_id: '117418',
        code: 'dienst-toeslagen',
        organization: 'Dienst Toeslagen',
      })
    ).toBe('/organisatie/117418')
  })

  it('falls back when the rootless branch has no code to use', () => {
    expect(organisatieLink({ org_id: 'gm0363', hierarchy_path: '' })).toBe(
      '/organisatie/gm0363'
    )
  })

  it('falls back when the hierarchy branch has no name to slugify', () => {
    expect(
      organisatieLink({ org_id: '117418', hierarchy_path: 'mnre1090' })
    ).toBe('/organisatie/117418')
  })

  it('builds the canonical path when the row carries what it needs', () => {
    expect(
      organisatieLink({
        org_id: '117418',
        code: 'dienst-toeslagen',
        organization: 'Dienst Toeslagen',
        hierarchy_path: 'mnre1090',
      })
    ).toBe('/organisatie/mnre1090/117418/dienst-toeslagen')
  })
})
