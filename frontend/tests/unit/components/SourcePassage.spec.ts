import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { createI18n } from 'vue-i18n'

import nl from '../../../locales/nl.json'
import SourcePassage from '../../../app/components/SourcePassage.vue'
import { PASSAGE_BLOCK_CLASS } from '../../../app/composables/useSourcePassage'

// Zoals i18n.config.ts: met escapeParameter, dus een ' in de citaatwoorden wordt &apos;.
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

const route = reactive({
  path: '/nl/algoritmekader/x',
  query: {} as Record<string, string>,
  hash: '',
})
vi.stubGlobal('useRoute', () => route)
const replace = vi.fn((to: { query: Record<string, string>; hash: string }) => {
  route.query = to.query
  route.hash = to.hash
})
vi.stubGlobal('useRouter', () => ({ replace }))

const BODY = `
<h2 id="toelichting">Toelichting</h2>
<p>Het systeem voor risicobeheer moet bestaan uit een gepland iteratief proces.</p>
<p>De organisatie beperkt de risico's voor de gezondheid.</p>
`

let root: HTMLElement
let wrapper: VueWrapper | undefined

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn()
  document.body.innerHTML = `<main><h1>Titel</h1><div class="ak-body">${BODY}</div></main>`
  // Zoals de layouts: de root is <main>, met de <h1> van de pagina erin.
  root = document.querySelector('main') as HTMLElement
})

afterEach(() => wrapper?.unmount())

const mountFor = async (query: Record<string, string>, hash = '') => {
  route.query = query
  route.hash = hash
  wrapper = mount(SourcePassage, {
    props: { root },
    attachTo: root,
  })
  await wrapper.vm.$nextTick()
  return wrapper
}

describe('SourcePassage', () => {
  it('shows nothing on a page opened without a source link', async () => {
    const w = await mountFor({})
    expect(w.find('.source-passage').exists()).toBe(false)
  })

  it('names where the passage starts and ends, and announces it', async () => {
    const w = await mountFor({
      bron_van: 'Het systeem voor risicobeheer',
      bron_tot: 'iteratief proces.',
    })
    const text = w.find('.source-passage__text').text()
    expect(text).toContain('geel gemarkeerde passage')
    expect(
      w.find('.source-passage__text .visually-hidden').element.textContent
    ).toBe(
      ' Die loopt van ‘Het systeem voor risicobeheer’ tot en met ‘iteratief proces’.'
    )
    expect(text).toContain('pagina. Die loopt')
    expect(w.find('[aria-live="polite"]').text()).toBe(text)
  })

  it('keeps an apostrophe in the quoted words readable', async () => {
    const w = await mountFor({
      bron_van: "De organisatie beperkt de risico's",
      bron_tot: 'voor de gezondheid.',
    })
    const text = w.find('.source-passage__text').text()
    expect(text).toContain("risico's")
    expect(text).not.toContain('&apos;')
  })

  it('names only the start when the page cuts the passage short', async () => {
    const w = await mountFor({
      bron_van: 'Het systeem voor risicobeheer',
      bron_tot: 'woorden die deze pagina afkapt.',
    })
    expect(
      w.find('.source-passage__text .visually-hidden').element.textContent
    ).toBe(' Het gaat om ‘Het systeem voor risicobeheer’.')
  })

  const found = {
    bron_van: 'Het systeem voor risicobeheer',
    bron_tot: 'iteratief proces.',
  }
  const press = (key: string, shiftKey = false) =>
    (document.activeElement ?? document.body).dispatchEvent(
      new KeyboardEvent('keydown', { key, shiftKey, bubbles: true })
    )

  it('focuses the passage with a hint about the button and Escape', async () => {
    const w = await mountFor(found)
    const passage = root.querySelector('p') as HTMLElement
    expect(document.activeElement).toBe(passage)
    expect(passage.textContent).toContain(
      'Knop ‘Markering sluiten’ staat bovenaan de pagina. Druk op Tab'
    )
    const button = w.find('button')
    expect(button.attributes('tabindex')).toBe('-1')
    expect(button.attributes('aria-keyshortcuts')).toBe('Escape')
  })

  it('moves Tab from the passage to the button and Shift+Tab past the passage', async () => {
    root
      .querySelector('h2')!
      .insertAdjacentHTML('afterbegin', '<a href="#toelichting">#</a>')
    const before = root.querySelector('a') as HTMLElement
    const rects = vi
      .spyOn(Element.prototype, 'getClientRects')
      .mockReturnValue([{}] as unknown as DOMRectList)
    const w = await mountFor(found)
    const passage = root.querySelector('p') as HTMLElement

    press('Tab')
    expect(document.activeElement).toBe(w.find('button').element)
    expect(passage.textContent).not.toContain('Druk op Tab')

    press('Tab', true)
    expect(document.activeElement).toBe(before)

    press('Tab')
    expect(document.activeElement).toBe(w.find('button').element)
    rects.mockRestore()
  })

  it('closes with Escape from the button and says so on the passage', async () => {
    const w = await mountFor(found)
    press('Tab')

    press('Escape')
    await nextTick()
    const passage = root.querySelector('p') as HTMLElement
    expect(w.find('.source-passage').exists()).toBe(false)
    expect(document.activeElement).toBe(passage)
    expect(passage.textContent).toContain('Markering gesloten.')
  })

  it('closes with Escape on the passage and announces it', async () => {
    const w = await mountFor(found)

    press('Escape')
    await nextTick()
    expect(w.find('.source-passage').exists()).toBe(false)
    expect(document.activeElement).toBe(root.querySelector('p'))
    expect(w.find('[aria-live="polite"]').text()).toBe('Markering gesloten.')
  })

  it('leaves Escape to another focused control', async () => {
    const w = await mountFor({
      bron_van: 'Het systeem voor risicobeheer',
      bron_tot: 'iteratief proces.',
    })
    const input = document.createElement('input')
    document.body.append(input)
    input.focus()

    input.dispatchEvent(
      new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })
    )
    await nextTick()
    expect(w.find('.source-passage').exists()).toBe(true)
  })

  it('keeps focus on the passage once the marking is closed', async () => {
    const w = await mountFor({
      bron_van: 'Het systeem voor risicobeheer',
      bron_tot: 'iteratief proces.',
    })
    const passage = root.querySelector('p') as HTMLElement
    expect(passage.classList.contains(PASSAGE_BLOCK_CLASS)).toBe(true)

    const button = w.find('button')
    ;(button.element as HTMLButtonElement).focus()
    await button.trigger('click')
    expect(w.find('.source-passage').exists()).toBe(false)
    expect(passage.classList.contains(PASSAGE_BLOCK_CLASS)).toBe(false)
    expect(document.activeElement).toBe(passage)
  })

  it('drops the source link from the url on close, so a reload stays unmarked', async () => {
    const w = await mountFor({ ...found, tab: 'x' }, '#toelichting')
    replace.mockClear()

    press('Escape')
    await nextTick()
    await nextTick()
    expect(replace).toHaveBeenCalledWith({
      query: { tab: 'x' },
      hash: '#toelichting',
    })
    expect(w.find('.source-passage').exists()).toBe(false)
    expect(w.find('[aria-live="polite"]').text()).toBe('Markering gesloten.')
  })

  it('marks the passage again when the source link is opened again', async () => {
    const w = await mountFor(found)
    press('Escape')
    await nextTick()

    route.query = { ...found }
    await nextTick()
    await nextTick()
    expect(w.find('.source-passage').exists()).toBe(true)
  })

  it('drops the source link from the url when closing a missing-passage notice', async () => {
    const w = await mountFor({ bron_van: 'komt niet voor' })
    replace.mockClear()

    await w.find('button').trigger('click')
    expect(replace).toHaveBeenCalledWith({ query: {}, hash: '' })
  })

  it('marks the passage again when the page replaces its content', async () => {
    await mountFor({
      bron_van: 'Het systeem voor risicobeheer',
      bron_tot: 'iteratief proces.',
    })
    // Zoals de algoritmepagina na het laden de accordeons door tabbladen vervangt.
    root.querySelector('.ak-body')!.innerHTML = BODY
    await new Promise((resolve) => setTimeout(resolve))
    const passage = root.querySelector('p') as HTMLElement
    expect(passage.classList.contains(PASSAGE_BLOCK_CLASS)).toBe(true)
    expect(document.activeElement).toBe(passage)
  })

  it('says a missing passage is missing and focuses its section', async () => {
    const w = await mountFor(
      { bron_van: 'Deze zin is herschreven', bron_tot: 'niet meer.' },
      '#toelichting'
    )
    expect(w.find('.source-passage').text()).toContain('niet meer letterlijk')
    expect(document.activeElement?.id).toBe('toelichting')

    await w.find('button').trigger('click')
    expect(w.find('.source-passage').exists()).toBe(false)
    expect(document.activeElement?.tagName).toBe('H1')
  })
})
