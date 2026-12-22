import { describe, it, expect, vi } from 'vitest'
import { mount } from '@vue/test-utils'

import AppTable from '../../../app/components/algoritme/AppTable.vue'

vi.stubGlobal('ref', ref)
vi.stubGlobal('useI18n', () => ({ t: (key: string) => key }))

const tableProperties = [
  { key: 'naam', keyLabel: 'Naam', keyDescription: 'uitleg', value: 'Foo' },
]

const mountTable = () =>
  mount(AppTable, {
    props: { tableProperties },
    global: { stubs: { ParseUrl: true, ListifyString: true } },
  })

describe('AppTable info-toggle (#11)', () => {
  it('points aria-controls at the description it reveals', async () => {
    const wrapper = mountTable()
    const toggle = wrapper.get('.question-mark')

    expect(toggle.attributes('aria-controls')).toBe('prop-desc-naam')
    expect(wrapper.find('#prop-desc-naam').exists()).toBe(false)

    await toggle.trigger('click')

    expect(toggle.attributes('aria-expanded')).toBe('true')
    expect(wrapper.find('#prop-desc-naam').exists()).toBe(true)
  })
})
