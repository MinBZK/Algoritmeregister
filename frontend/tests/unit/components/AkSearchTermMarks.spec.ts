import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { createI18n } from 'vue-i18n'

import nl from '../../../locales/nl.json'
import AkSearchTermMarks from '../../../app/components/algoritmekader/AkSearchTermMarks.vue'

const i18n = createI18n({
  legacy: false,
  locale: 'nl',
  messages: { nl },
  escapeParameter: true,
})

vi.stubGlobal('ref', ref)
vi.stubGlobal('watch', watch)
vi.stubGlobal('onMounted', onMounted)
vi.stubGlobal('onBeforeUnmount', onBeforeUnmount)
vi.stubGlobal('useI18n', () => ({ t: i18n.global.t }))
vi.stubGlobal('nextTick', nextTick)
vi.stubGlobal('useNuxtApp', () => ({ hook: () => () => {} }))

const route = reactive({ query: {} as Record<string, string>, hash: '' })
vi.stubGlobal('useRoute', () => route)
const replace = vi.fn((to: { query: Record<string, string>; hash: string }) => {
  route.query = to.query
  route.hash = to.hash
})
vi.stubGlobal('useRouter', () => ({ replace }))

let root: HTMLElement
let wrapper: VueWrapper | undefined

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn()
  document.body.innerHTML = `<main><h1>Impact Assessment</h1>
    <p id="intro">Het IAMA is een instrument.</p>
    <h2 id="relevantie">Relevantie</h2>
    <p id="relevant">Het IAMA staat in de belangstelling.</p></main>`
  root = document.querySelector('main') as HTMLElement
})

afterEach(() => wrapper?.unmount())

const mountFor = async (query: Record<string, string>, hash = '') => {
  route.query = query
  route.hash = hash
  wrapper = mount(AkSearchTermMarks, { props: { root }, attachTo: root })
  await wrapper.vm.$nextTick()
  return wrapper
}

describe('AkSearchTermMarks', () => {
  it('shows nothing without a zoekterm', async () => {
    const view = await mountFor({})

    expect(view.find('.source-passage').exists()).toBe(false)
  })

  it('announces the marked search term with the search wording', async () => {
    const view = await mountFor({ zoekterm: 'iama' })

    expect(view.get('.source-passage').text()).toContain(
      'Je zoekterm ‘iama’ is geel gemarkeerd op deze pagina.'
    )
    expect(view.text()).not.toContain('assistent')
  })

  it('shows an apostrophe in the search term as typed', async () => {
    const view = await mountFor({ zoekterm: "iama's" })

    expect(view.get('.source-passage').text()).toContain("‘iama's’")
  })

  it('counts the occurrences for screen readers', async () => {
    const view = await mountFor({ zoekterm: 'iama' })

    expect(view.get('[aria-live]').text()).toBe(
      'Je zoekterm ‘iama’ is 2 keer geel gemarkeerd op deze pagina.'
    )
  })

  it('scrolls to the first occurrence in the linked section', async () => {
    await mountFor({ zoekterm: 'iama' }, '#relevantie')

    expect(vi.mocked(Element.prototype.scrollIntoView).mock.contexts[0]).toBe(
      document.getElementById('relevant')
    )
  })

  it('focuses the close button, described by the notice', async () => {
    const view = await mountFor({ zoekterm: 'iama' })
    await nextTick()

    const button = view.get('button').element
    expect(document.activeElement).toBe(button)
    expect(button.textContent?.trim()).toBe('Markering sluiten')
    expect(
      document.getElementById(button.getAttribute('aria-describedby') ?? '')
    ).toBe(view.get('.source-passage__text').element)
  })

  it('closes the marking with Escape from the button', async () => {
    const view = await mountFor({ zoekterm: 'iama' })
    await nextTick()
    expect(view.get('button').attributes('aria-keyshortcuts')).toBe('Escape')

    document.activeElement?.dispatchEvent(
      new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })
    )
    await nextTick()
    expect(view.find('.source-passage').exists()).toBe(false)
    expect(document.activeElement?.tagName).toBe('H1')
  })

  it('drops the zoekterm from the url on close, so a reload stays unmarked', async () => {
    const view = await mountFor({ zoekterm: 'iama', tab: 'x' }, '#relevantie')
    replace.mockClear()

    await view.get('button').trigger('click')
    await nextTick()
    expect(replace).toHaveBeenCalledWith({
      query: { tab: 'x' },
      hash: '#relevantie',
    })
    expect(view.find('.source-passage').exists()).toBe(false)
    expect(document.activeElement?.tagName).toBe('H1')
  })

  it('marks the term again when the search result is opened again', async () => {
    const view = await mountFor({ zoekterm: 'iama' })
    await view.get('button').trigger('click')
    await nextTick()

    route.query = { zoekterm: 'iama' }
    await nextTick()
    await nextTick()
    expect(view.find('.source-passage').exists()).toBe(true)
  })

  it('leaves Escape to another focused control', async () => {
    const view = await mountFor({ zoekterm: 'iama' })
    const input = document.createElement('input')
    document.body.append(input)
    input.focus()

    input.dispatchEvent(
      new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })
    )
    await nextTick()
    expect(view.find('.source-passage').exists()).toBe(true)
  })

  it('says so when the term is not on the page', async () => {
    const view = await mountFor({ zoekterm: 'grondrechten' })

    expect(view.get('.source-passage').text()).toContain(
      'staat niet letterlijk op deze pagina'
    )
    expect(view.get('button').text()).toBe('Melding sluiten')
  })

  it('closing removes the notice and moves focus to the page title', async () => {
    const view = await mountFor({ zoekterm: 'iama' })

    await view.get('button').trigger('click')

    expect(view.find('.source-passage').exists()).toBe(false)
    expect(document.activeElement?.tagName).toBe('H1')
  })
})
