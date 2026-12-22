import { describe, it, expect, vi } from 'vitest'
import { mount } from '@vue/test-utils'

import MailLink from '../../../app/components/MailLink.vue'

// Stub Nuxt's auto-imported useI18n. Returns a passthrough `t` function so
// translation keys appear literally in the test output and we don't need to
// load locale JSON.
vi.stubGlobal('useI18n', () => ({ t: (key: string) => key }))

describe('MailLink', () => {
  it('renders an external mail anchor with the given href, target=_blank, and the mailLink sr-only hint', () => {
    const wrapper = mount(MailLink, {
      props: { href: 'mailto:contact@example.test' },
      slots: { default: 'Email us' },
    })

    const a = wrapper.get('a')
    expect(a.attributes('href')).toBe('mailto:contact@example.test')
    expect(a.attributes('target')).toBe('_blank')
    expect(a.classes()).toContain('is-external-mail-icon')
    expect(a.text()).toContain('Email us')
    expect(wrapper.get('.visually-hidden').text()).toBe('mailLink')
  })
})
