import { describe, it, expect, vi } from 'vitest'
import { mount } from '@vue/test-utils'

import AccordionRow from '../../../app/components/algoritme/AccordionRow.vue'

// `~~/utils`' index runs Nuxt composables at module load; the component only
// needs `changeHash` (fired on toggle, not exercised here), so mock it.
// vi.mock is hoisted above all imports by vitest, so placing it here is fine.
vi.mock('~~/utils', () => ({ changeHash: () => {} }))

// Nuxt auto-imports; vitest needs them as globals. watch/onMounted are no-ops
// so `expanded` keeps its initial `true` and the property rows render.
vi.stubGlobal('ref', ref)
vi.stubGlobal('watch', () => {})
vi.stubGlobal('onMounted', () => {})
vi.stubGlobal('nextTick', () => Promise.resolve())
vi.stubGlobal('useI18n', () => ({ t: (key: string) => key }))
vi.stubGlobal('useState', (_key: string, init?: () => unknown) =>
  ref(init ? init() : undefined)
)

const groupProps = {
  key: 'algemeen',
  keyLabel: 'Algemene informatie',
  properties: [
    { key: 'naam', keyLabel: 'Naam', keyDescription: 'uitleg', value: 'Foo' },
  ],
}

const mountRow = () =>
  mount(AccordionRow, {
    props: { groupProps },
    global: { stubs: { ParseUrl: true, ListifyString: true } },
  })

describe('AccordionRow heading outline (#8)', () => {
  it('keeps the group heading at level 2', () => {
    const heading = mountRow().get('.accordion__item__heading')
    expect(heading.element.tagName).toBe('H2')
  })

  it('renders each property heading at level 3, not a second h2', () => {
    const wrapper = mountRow()

    expect(wrapper.find('.headpiece h3').exists()).toBe(true)
    expect(wrapper.find('.headpiece h2').exists()).toBe(false)
    expect(wrapper.get('.headpiece h3').text()).toContain('Naam')
  })
})

describe('AccordionRow info-toggle (#11)', () => {
  it('points aria-controls at the description it reveals', async () => {
    const wrapper = mountRow()
    const toggle = wrapper.get('.question-mark')

    // The toggle always advertises the id it controls.
    expect(toggle.attributes('aria-controls')).toBe('prop-desc-naam')
    // The description is only in the DOM once expanded, and it carries that id.
    expect(wrapper.find('#prop-desc-naam').exists()).toBe(false)

    await toggle.trigger('click')

    expect(toggle.attributes('aria-expanded')).toBe('true')
    expect(wrapper.find('#prop-desc-naam').exists()).toBe(true)
  })
})
