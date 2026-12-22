import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { h, ref, watch, onMounted } from 'vue'

import ParseUrl from '../../../app/components/ParseUrl.vue'

vi.stubGlobal('ref', ref)
vi.stubGlobal('watch', watch)
vi.stubGlobal('onMounted', onMounted)
vi.stubGlobal('useI18n', () => ({ t: (key: string) => key }))

const hrefsFor = async (text: string) => {
  const wrapper = mount(ParseUrl, { slots: { default: text } })
  await flushPromises()
  return wrapper.findAll('a').map((a) => a.attributes('href'))
}

describe('ParseUrl', () => {
  it('links a plain url', async () => {
    expect(await hrefsFor('zie https://example.nl/pagina')).toEqual([
      'https://example.nl/pagina',
    ])
  })

  it('keeps balanced parentheses inside a url', async () => {
    expect(
      await hrefsFor(
        'https://avgregisterrijksoverheid.nl/verwerkingen/stuurinformatie-(bi-vest)-(2021)'
      )
    ).toEqual([
      'https://avgregisterrijksoverheid.nl/verwerkingen/stuurinformatie-(bi-vest)-(2021)',
    ])
    expect(
      await hrefsFor('https://example.nl/buurtstraatquote-(bsq)/')
    ).toEqual(['https://example.nl/buurtstraatquote-(bsq)/'])
  })

  it('excludes trailing punctuation and an unbalanced closing parenthesis', async () => {
    expect(await hrefsFor('https://example.nl/a-(2021).')).toEqual([
      'https://example.nl/a-(2021)',
    ])
    expect(await hrefsFor('(zie https://example.nl/a)')).toEqual([
      'https://example.nl/a',
    ])
  })

  it('links an email address', async () => {
    expect(await hrefsFor('mail info@example.nl')).toEqual([
      'mailto:info@example.nl',
    ])
  })

  it('turns www. into an https link', async () => {
    expect(await hrefsFor('zie www.example.nl')).toEqual(['https://example.nl'])
  })
})

describe('ParseUrl with HTML content', () => {
  const mountHtml = async (html: string) => {
    const wrapper = mount(ParseUrl, {
      slots: { default: () => h('div', { innerHTML: html }) },
    })
    await flushPromises()
    return wrapper
  }

  it.each([
    'https://x.nl/onmouseover=alert(document.domain)//',
    'https://x.nl/hidden/x=y',
  ])('leaves a url inside an attribute value alone: %s', async (title) => {
    const wrapper = await mountHtml(`<p title="${title}">hover me</p>`)
    const p = wrapper.find('p')
    expect(Object.keys(p.attributes())).toEqual(['title'])
    expect(p.attributes('title')).toBe(title)
    expect(wrapper.findAll('a')).toHaveLength(0)
  })

  it('keeps an existing link as one link', async () => {
    const wrapper = await mountHtml(
      '<p>Site: <a href="https://organisatie.nl">https://organisatie.nl</a></p>'
    )
    const links = wrapper.findAll('a')
    expect(links.map((a) => a.attributes('href'))).toEqual([
      'https://organisatie.nl',
    ])
    expect(links[0].text()).toBe('https://organisatie.nl')
  })

  it('links a url in text between tags', async () => {
    const wrapper = await mountHtml(
      '<p>Mail <b>info@example.nl</b> of zie https://example.nl/contact</p>'
    )
    expect(wrapper.findAll('a').map((a) => a.attributes('href'))).toEqual([
      'mailto:info@example.nl',
      'https://example.nl/contact',
    ])
  })

  it('keeps escaped markup in text as text', async () => {
    const wrapper = await mountHtml(
      '<p>&lt;img src=x onerror=alert(1)&gt; https://example.nl</p>'
    )
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.find('p').text()).toContain('<img src=x onerror=alert(1)>')
  })
})
