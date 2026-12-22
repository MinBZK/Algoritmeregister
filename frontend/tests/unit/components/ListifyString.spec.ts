import { describe, it, expect, vi } from 'vitest'
import { mount } from '@vue/test-utils'

import ListifyString from '../../../app/components/ListifyString.vue'

// Nuxt auto-imports these at the macro level; vitest needs them as globals.
vi.stubGlobal('computed', computed)
vi.stubGlobal('ref', ref)

describe('ListifyString', () => {
  it('renders raw text as v-html in a custom-html div when given a string', () => {
    const wrapper = mount(ListifyString, {
      props: { text: '<p>hello <b>world</b></p>' },
    })

    const div = wrapper.get('div')
    expect(div.classes()).toContain('width-sizing')
    expect(div.classes()).toContain('custom-html')
    expect(div.html()).toContain('<p>hello <b>world</b></p>')
  })

  it('renders an unordered list of cells when given a multi-element string array', () => {
    const wrapper = mount(ListifyString, {
      props: { text: ['apple', 'banana', 'cherry'] },
    })

    expect(wrapper.get('.width-sizing').exists()).toBe(true)
    const items = wrapper.findAll('li')
    expect(items).toHaveLength(3)
    expect(items[0]?.text()).toBe('apple')
    expect(items[2]?.text()).toBe('cherry')
  })

  it('falls through to the default branch for a single-element string array (no list rendering)', () => {
    const wrapper = mount(ListifyString, {
      props: { text: ['only-one'] },
    })

    // Default branch (v-html) — no <ul> rendered for arrays of length 1
    expect(wrapper.find('ul').exists()).toBe(false)
  })

  it('renders the list-with-links single variant for a one-item object array', () => {
    const wrapper = mount(ListifyString, {
      props: {
        text: [{ title: 'Source', link: 'https://example.test' }] as never,
      },
    })

    // The single-item variant doesn't render <ul>; it renders the title (and link if present) directly.
    expect(wrapper.find('ul').exists()).toBe(false)
    expect(wrapper.text()).toContain('Source')
    expect(wrapper.text()).toContain('https://example.test')
  })

  it('renders the list-with-links multi variant for a multi-item object array', () => {
    const wrapper = mount(ListifyString, {
      props: {
        text: [
          { title: 'Source A', link: 'https://a.test' },
          { title: 'Source B', link: null },
        ] as never,
      },
    })

    const items = wrapper.findAll('li')
    expect(items).toHaveLength(2)
    // First item has a link
    expect(items[0]?.text()).toContain('Source A')
    expect(items[0]?.text()).toContain('https://a.test')
    // Second item omits the link line because the link is null
    expect(items[1]?.text()).toContain('Source B')
    expect(items[1]?.text()).not.toContain('null')
  })

  it('applies padding-left-1 class when listStyle is true (simple array)', () => {
    const wrapper = mount(ListifyString, {
      props: { text: ['a', 'b'], listStyle: true },
    })
    expect(wrapper.get('.width-sizing').classes()).toContain('padding-left-1')
  })
})
