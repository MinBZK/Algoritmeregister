import { describe, it, expect, vi } from 'vitest'

// `error-serialization.ts` calls the Nitro auto-import `defineNitroPlugin` at module
// top level; Vitest (plain Node, no Nitro runtime) never provides it. Stub it before
// importing -- same reasoning as `tests/unit/setup.ts`'s `v-internal-links` stub for
// the analogous Nuxt-plugin case.
vi.stubGlobal('defineNitroPlugin', (fn: unknown) => fn)

const { sanitizeError, extractSafeProperties } =
  await import('../../../server/plugins/error-serialization')

// `sanitizeError`/`extractSafeProperties` (Cognitive Complexity 26, SonarQube
// `typescript:S3776`) had no test coverage at all. Refactored `extractSafeProperties`
// into a table-driven pass over the fixed safe fields (SAFE_FIELD_SPECS) plus a small
// helper for the "copy any other primitive" loop; these tests pin the original
// behaviour of both.

describe('sanitizeError', () => {
  it('passes through falsy values unchanged', () => {
    expect(sanitizeError(null)).toBeNull()
    expect(sanitizeError(undefined)).toBeUndefined()
    expect(sanitizeError('')).toBe('')
  })

  it('deep-clones an already-plain object via JSON round-trip', () => {
    const error = { statusCode: 404, nested: { a: 1 } }
    const result = sanitizeError(error)
    expect(result).toEqual(error)
    expect(result).not.toBe(error)
    expect(result.nested).not.toBe(error.nested)
  })

  it('falls back to extractSafeProperties when JSON serialization fails (circular ref)', () => {
    const error: Record<string, unknown> = { message: 'boom' }
    error.self = error // circular -> JSON.stringify throws

    const result = sanitizeError(error)
    expect(result.message).toBe('boom')
    expect(result.statusCode).toBe(500)
  })

  it('extracts safe properties from a non-plain object (e.g. an Error instance)', () => {
    const error = new Error('kaboom')
    const result = sanitizeError(error)
    expect(result.message).toBe('kaboom')
    expect(result.statusCode).toBe(500)
    expect(result.statusMessage).toBe('kaboom')
  })
})

describe('extractSafeProperties', () => {
  it('uses statusCode over status, and falls back to 500 when neither is present', () => {
    expect(
      extractSafeProperties({ statusCode: 418, status: 400 }).statusCode
    ).toBe(418)
    expect(extractSafeProperties({ status: 400 }).statusCode).toBe(400)
    expect(extractSafeProperties({}).statusCode).toBe(500)
  })

  it('uses statusMessage over message, and falls back to a default', () => {
    expect(
      extractSafeProperties({ statusMessage: 'Teapot', message: 'other' })
        .statusMessage
    ).toBe('Teapot')
    expect(
      extractSafeProperties({ message: 'only message' }).statusMessage
    ).toBe('only message')
    expect(extractSafeProperties({}).statusMessage).toBe(
      'Internal Server Error'
    )
  })

  it('defaults message independently of statusMessage', () => {
    expect(extractSafeProperties({}).message).toBe('An error occurred')
    expect(extractSafeProperties({ message: 'hi' }).message).toBe('hi')
  })

  it('coerces fatal/unhandled to booleans and defaults both to false', () => {
    const result = extractSafeProperties({ fatal: 1, unhandled: 0 })
    expect(result.fatal).toBe(true)
    expect(result.unhandled).toBe(false)
    expect(extractSafeProperties({}).fatal).toBe(false)
    expect(extractSafeProperties({}).unhandled).toBe(false)
  })

  it('recursively sanitizes a truthy data property via the dedicated data branch', () => {
    const withData = extractSafeProperties({ data: { code: 'X' } })
    expect(withData.data).toEqual({ code: 'X' })
  })

  it('a falsy data property falls through to the generic properties loop, which copies null as-is', () => {
    // The dedicated `if ('data' in obj && obj.data)` branch only fires for a truthy
    // value; a falsy `data: null` skips it and is picked up by the generic "other
    // properties" loop afterwards instead (its `key in safe` guard doesn't yet see
    // `data`, since the dedicated branch never ran) -- inherited from the original,
    // unrefactored code, not something introduced here.
    expect(extractSafeProperties({ data: null }).data).toBeNull()
  })

  it('copies extra primitive and null properties not already covered by the safe fields', () => {
    const result = extractSafeProperties({
      extra: 'value',
      count: 3,
      flag: true,
      n: null,
    })
    expect(result.extra).toBe('value')
    expect(result.count).toBe(3)
    expect(result.flag).toBe(true)
    expect(result.n).toBeNull()
  })

  it('drops function and undefined properties', () => {
    const result = extractSafeProperties({ fn: () => 1, missing: undefined })
    expect('fn' in result).toBe(false)
    expect('missing' in result).toBe(false)
  })

  it('recursively sanitizes nested object properties', () => {
    const result = extractSafeProperties({ meta: { nested: 'ok' } })
    expect(result.meta).toEqual({ nested: 'ok' })
  })

  it('does not let a nested-property sanitization failure abort the whole extraction', () => {
    // A getter that throws when read makes `sanitizeError` on that value throw,
    // which the per-key try/catch inside the "other properties" loop must swallow
    // without losing the rest of the safe fields already collected.
    const obj: Record<string, unknown> = { message: 'still here' }
    Object.defineProperty(obj, 'broken', {
      enumerable: true,
      get() {
        throw new Error('cannot read this')
      },
    })

    const result = extractSafeProperties(obj)
    expect(result.message).toBe('still here')
    expect('broken' in result).toBe(false)
  })
})
