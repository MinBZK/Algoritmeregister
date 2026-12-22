import { describe, it, expect, vi } from 'vitest'

import { useTextLoader } from '../../../app/composables/useTextLoader'

const supportingTextRef = ref<Record<string, unknown> | null>(null)
const statusRef = ref<'idle' | 'pending' | 'success' | 'error'>('success')
const executeMock = vi.fn()

vi.mock('@/services/textLoader', () => ({
  getAllContent: () => ({
    data: supportingTextRef,
    status: statusRef,
    execute: executeMock,
  }),
}))

const currentLocaleRef = ref('nl')
vi.stubGlobal('useI18n', () => ({ locale: currentLocaleRef }))
vi.stubGlobal('computed', computed)

describe('useTextLoader', () => {
  it('returns the key verbatim when supportingText is not loaded yet', () => {
    supportingTextRef.value = null
    const { p } = useTextLoader()
    expect(p('some.key.here')).toBe('some.key.here')
  })

  it('resolves a dotted path into the nested supporting-text value', () => {
    supportingTextRef.value = {
      nl: { search: { hint: 'Zoek hier' } },
    }
    const { p } = useTextLoader()
    expect(p('search.hint')).toBe('Zoek hier')
  })

  it('substitutes the {localised_url} marker with the current locale prefix', () => {
    supportingTextRef.value = {
      nl: { cta: { link: 'Bezoek {localised_url}/algoritme' } },
    }
    const { p } = useTextLoader()
    expect(p('cta.link')).toBe('Bezoek /nl/algoritme')
  })

  it('substitutes {key} placeholders using the provided map', () => {
    supportingTextRef.value = {
      nl: { greet: 'Hallo {name}, welkom op {site}' },
    }
    const { p } = useTextLoader()
    expect(p('greet', { name: 'Amir', site: 'Algoritmeregister' })).toBe(
      'Hallo Amir, welkom op Algoritmeregister'
    )
  })

  it('returns the key on a malformed path (caught try/catch path)', () => {
    supportingTextRef.value = { nl: { onlyTop: 'x' } }
    const { p } = useTextLoader()
    // .deeper.than.exists → reduce will return undefined → .replace throws
    expect(p('onlyTop.deeper')).toBe('onlyTop.deeper')
  })

  it('exposes a computed `locale` reflecting the current locale', () => {
    const { locale } = useTextLoader()
    expect(locale.value).toBe('nl')
  })
})
