import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import AlgregButton from '@/components/AlgregButton.vue'

describe('AlgregButton', () => {
  it('renders a button with the label and default theme class', () => {
    const wrapper = mount(AlgregButton, {
      props: { label: 'Save' },
      global: { stubs: { 'warning-dialog': true } },
    })

    const button = wrapper.get('button')
    expect(button.text()).toContain('Save')
    expect(button.classes()).toContain('algreg-button-theme-default')
    expect(button.attributes('disabled')).toBeUndefined()
  })

  it('applies the chosen theme as a CSS class', () => {
    const wrapper = mount(AlgregButton, {
      props: { label: 'Delete', theme: 'delete' },
      global: { stubs: { 'warning-dialog': true } },
    })
    expect(wrapper.get('button').classes()).toContain(
      'algreg-button-theme-delete'
    )
  })

  it('emits "confirm" on click when warnWithDialog is false', async () => {
    const wrapper = mount(AlgregButton, {
      props: { label: 'Save', warnWithDialog: false },
      global: { stubs: { 'warning-dialog': true } },
    })

    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('confirm')).toBeTruthy()
    expect(wrapper.emitted('confirm')).toHaveLength(1)
  })

  it('does NOT emit "confirm" on click when warnWithDialog is true (dialog handles it)', async () => {
    const wrapper = mount(AlgregButton, {
      props: { label: 'Delete', warnWithDialog: true },
      global: { stubs: { 'warning-dialog': true } },
    })

    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('confirm')).toBeFalsy()
  })

  it('renders the slot when provided (overrides the label)', () => {
    const wrapper = mount(AlgregButton, {
      props: { label: 'Save' },
      slots: { default: '<span>Custom</span>' },
      global: { stubs: { 'warning-dialog': true } },
    })

    expect(wrapper.get('button').html()).toContain('<span>Custom</span>')
  })

  it('respects the disabled prop', () => {
    const wrapper = mount(AlgregButton, {
      props: { label: 'X', disabled: true },
      global: { stubs: { 'warning-dialog': true } },
    })

    expect(wrapper.get('button').attributes('disabled')).toBeDefined()
  })
})
