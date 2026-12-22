import { describe, it, expect, vi } from 'vitest'

// The plugin calls the Nitro auto-import `defineNitroPlugin` at module top level,
// which plain Vitest does not provide.
vi.stubGlobal('defineNitroPlugin', (fn: unknown) => fn)

const { stripEmptyStyle } =
  await import('../../../server/plugins/strip-empty-style')

describe('stripEmptyStyle', () => {
  it('removes an empty style attribute, as rendered by @nuxt/icon', () => {
    const icon =
      '<span class="iconify i-ic:round-search nuxt-icon" aria-hidden="true" style="" data-v-9e523c34>'

    expect(stripEmptyStyle(icon)).toBe(
      '<span class="iconify i-ic:round-search nuxt-icon" aria-hidden="true" data-v-9e523c34>'
    )
  })

  it('handles a self-closing tag and several elements', () => {
    expect(stripEmptyStyle('<br style=""/><i style="">a</i>')).toBe(
      '<br/><i>a</i>'
    )
  })

  it('leaves a non-empty style alone', () => {
    const html = '<div style="display:none;">x</div>'

    expect(stripEmptyStyle(html)).toBe(html)
  })

  it('does not touch the same text outside a tag', () => {
    const html =
      '<p>use style="" to reset</p><script>var s=\' style=""\'</script>'

    expect(stripEmptyStyle(html)).toBe(html)
  })

  it('does not match an attribute that only ends in "style"', () => {
    const html = '<div data-style="">x</div>'

    expect(stripEmptyStyle(html)).toBe(html)
  })

  it('stays fast on a long run of spaces in an attribute value', () => {
    const html = '<a title="' + ' '.repeat(32_000) + 'x" style="">t</a>'

    const start = performance.now()
    const result = stripEmptyStyle(html)

    expect(performance.now() - start).toBeLessThan(100)
    expect(result).not.toContain('style=""')
  })
})
