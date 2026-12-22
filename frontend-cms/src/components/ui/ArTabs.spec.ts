import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import ArTabs from './ArTabs.vue'

const tabs = [
  { value: 'inhoud', label: 'Inhoud' },
  { value: 'metadata', label: 'Metadata' },
  { value: 'revisies', label: 'Revisies' },
]

describe('ArTabs', () => {
  it('marks only the selected tab and keeps only it in the tab order', () => {
    const wrapper = mount(ArTabs, {
      props: { tabs, label: 'Onderdelen', modelValue: 'metadata' },
    })
    const buttons = wrapper.findAll('[role="tab"]')
    expect(buttons.map((b) => b.attributes('aria-selected'))).toEqual([
      'false',
      'true',
      'false',
    ])
    expect(buttons.map((b) => b.attributes('tabindex'))).toEqual([
      '-1',
      '0',
      '-1',
    ])
  })

  it('links each tab to its panel', () => {
    const wrapper = mount(ArTabs, {
      props: { tabs, label: 'Onderdelen', modelValue: 'inhoud' },
    })
    const tab = wrapper.find('[role="tab"]')
    const panel = wrapper.find(`#${tab.attributes('aria-controls')}`)
    expect(panel.attributes('role')).toBe('tabpanel')
    expect(panel.attributes('aria-labelledby')).toBe(tab.attributes('id'))
  })

  it.each([
    ['ArrowRight', 'inhoud', 'metadata'],
    ['ArrowLeft', 'inhoud', 'revisies'],
    ['ArrowRight', 'revisies', 'inhoud'],
    ['End', 'inhoud', 'revisies'],
    ['Home', 'revisies', 'inhoud'],
  ])('%s from %s selects %s', async (key, start, expected) => {
    const updates: string[] = []
    const wrapper = mount(ArTabs, {
      props: {
        tabs,
        label: 'Onderdelen',
        modelValue: start,
        'onUpdate:modelValue': (value: string) => {
          updates.push(value)
        },
      },
    })
    await wrapper.find('[role="tablist"]').trigger('keydown', { key })
    expect(updates).toEqual([expected])
  })

  it('ignores other keys', async () => {
    const updates: string[] = []
    const wrapper = mount(ArTabs, {
      props: {
        tabs,
        label: 'Onderdelen',
        modelValue: 'inhoud',
        'onUpdate:modelValue': (value: string) => {
          updates.push(value)
        },
      },
    })
    await wrapper.find('[role="tablist"]').trigger('keydown', { key: 'a' })
    expect(updates).toEqual([])
  })

  it('shows only the selected panel', () => {
    const wrapper = mount(ArTabs, {
      props: { tabs, label: 'Onderdelen', modelValue: 'metadata' },
      slots: {
        inhoud: '<p>Inhoud-paneel</p>',
        metadata: '<p>Metadata-paneel</p>',
        revisies: '<p>Revisies-paneel</p>',
      },
      attachTo: document.body,
    })
    const panels = wrapper.findAll('[role="tabpanel"]')
    expect(panels.map((p) => p.isVisible())).toEqual([false, true, false])
    wrapper.unmount()
  })
})
