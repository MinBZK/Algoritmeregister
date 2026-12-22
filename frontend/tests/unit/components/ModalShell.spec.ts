import { describe, it, expect, vi } from 'vitest'
import { mount } from '@vue/test-utils'

import ModalShell from '../../../app/components/ModalShell.vue'

// Stub the Nuxt auto-imports ModalShell relies on. The effects (focus trap,
// escape listener) are no-ops here — this test only checks rendered semantics.
vi.stubGlobal('ref', ref)
vi.stubGlobal('watch', () => {})
vi.stubGlobal('onMounted', () => {})
vi.stubGlobal('onBeforeUnmount', () => {})
vi.stubGlobal('nextTick', () => Promise.resolve())
vi.stubGlobal('useI18n', () => ({ t: (key: string) => key }))

const mountModal = (props: Record<string, unknown>) =>
  mount(ModalShell, {
    props: { modelValue: true, ...props },
    global: { stubs: { NuxtIcon: true } },
  })

describe('ModalShell dialog semantics (#10)', () => {
  it('renders a native open dialog marked aria-modal="true"', () => {
    const dialog = mountModal({}).get('dialog')
    expect(dialog.attributes()).toHaveProperty('open')
    expect(dialog.attributes('aria-modal')).toBe('true')
    expect(dialog.attributes('role')).toBeUndefined()
  })

  it('names the dialog via the labelledby prop when provided', () => {
    const dialog = mountModal({ labelledby: 'mobileFilterTitle' }).get('dialog')
    expect(dialog.attributes('aria-labelledby')).toBe('mobileFilterTitle')
  })

  it('omits aria-labelledby when no label id is given (no dead reference)', () => {
    const dialog = mountModal({}).get('dialog')
    expect(dialog.attributes('aria-labelledby')).toBeUndefined()
  })
})
