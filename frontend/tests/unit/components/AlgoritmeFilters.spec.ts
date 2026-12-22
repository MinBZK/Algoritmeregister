import { describe, it, expect, vi } from 'vitest'
import { mount } from '@vue/test-utils'

import AlgoritmeFilters from '../../../app/components/algoritme/AlgoritmeFilters.vue'

// Mobile branch renders the filter modal that used to carry a second <h1>.
vi.mock('@/composables/useMobile', () => ({
  useMobileBreakpoint: () => ({ medium: true }),
}))

vi.stubGlobal('computed', computed)
vi.stubGlobal('ref', ref)
vi.stubGlobal('useI18n', () => ({ t: (key: string) => key }))
vi.stubGlobal('useRoute', () => ({ query: {} }))

const mountMobileFilters = () =>
  mount(AlgoritmeFilters, {
    props: { selectedFilters: [], filterData: {} },
    global: {
      stubs: {
        // Render the modal's slot so the heading inside it is inspectable.
        FilterMobileFilter: { template: '<div><slot /></div>' },
        FilterMobileSelectedFilters: true,
        FilterSelectedFilters: true,
        FilterSingleSelect: true,
      },
    },
  })

describe('AlgoritmeFilters mobile modal heading (#14)', () => {
  it('renders the filter heading as <h2>, not a second <h1>', () => {
    const wrapper = mountMobileFilters()

    expect(wrapper.find('h1').exists()).toBe(false)
    expect(wrapper.find('h2').exists()).toBe(true)
  })

  it('routes the heading text through i18n instead of hardcoding it', () => {
    const wrapper = mountMobileFilters()

    // t() is stubbed to echo the key, so the key itself proves it is translated.
    expect(wrapper.find('h2').text()).toBe('filtersHeading')
  })

  it('gives the heading the id the dialog is labelled by (#10 labelling)', () => {
    const wrapper = mountMobileFilters()

    // MobileFilter passes labelledby="mobileFilterTitle" to ModalShell, so the
    // heading must carry that id for the dialog to have an accessible name.
    expect(wrapper.find('h2').attributes('id')).toBe('mobileFilterTitle')
  })
})
