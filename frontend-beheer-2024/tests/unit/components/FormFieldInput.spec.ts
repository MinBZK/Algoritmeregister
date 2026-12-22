import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import FormFieldInput from '@/components/FormFieldInput.vue'
import type { FormFieldProperties } from '@/types/form'

describe('FormFieldInput', () => {
  it('shows a fixed value as a native read-only text field', () => {
    const wrapper = mount(FormFieldInput, {
      props: {
        content: 'Gemeente X',
        type: 'fixed',
        fieldProperties: {} as FormFieldProperties,
        fieldKey: 'organization',
        unsavedChange: false,
        editorId: 'editor',
        labelId: 'label-organization',
        instructionsId: 'field-instructions-organization',
      },
    })

    const input = wrapper.get('input.fixed-display')
    expect(input.attributes('type')).toBe('text')
    expect(input.attributes()).toHaveProperty('readonly')
    expect((input.element as HTMLInputElement).value).toBe('Gemeente X')
    expect(input.attributes('aria-labelledby')).toBe('label-organization')
    expect(input.attributes('aria-describedby')).toBe(
      'field-instructions-organization'
    )
    expect(input.attributes('role')).toBeUndefined()
    expect(input.attributes('tabindex')).toBeUndefined()
  })
})
