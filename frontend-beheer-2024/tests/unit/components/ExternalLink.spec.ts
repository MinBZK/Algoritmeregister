import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import ExternalLink from '@/components/ExternalLink.vue'

describe('ExternalLink', () => {
  it('renders an anchor with the given href, target=_blank, and slot content', () => {
    const wrapper = mount(ExternalLink, {
      props: { href: 'https://example.test' },
      slots: { default: 'click me' },
    })

    const a = wrapper.get('a')
    expect(a.attributes('href')).toBe('https://example.test')
    expect(a.attributes('target')).toBe('_blank')
    expect(a.text()).toContain('click me')
  })

  it('always includes a screen-reader hint about opening in a new tab', () => {
    const wrapper = mount(ExternalLink, {
      props: { href: 'https://example.test' },
    })

    expect(wrapper.get('.sr-only').text()).toBe('(opent in nieuw tabblad)')
  })
})
