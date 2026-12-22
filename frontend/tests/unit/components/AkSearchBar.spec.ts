import { describe, it, expect, vi, beforeEach } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'

import AkSearchBar from '../../../app/components/algoritmekader/AkSearchBar.vue'

const suggestionsMock = vi.fn()
vi.mock('@/services/algoritmekader', () => ({
  default: {
    getSearchSuggestions: (...args: unknown[]) => suggestionsMock(...args),
  },
}))

const routerPush = vi.fn()
const routeObj = reactive<{ query: Record<string, string> }>({ query: {} })

vi.stubGlobal('computed', computed)
vi.stubGlobal('ref', ref)
vi.stubGlobal('watch', watch)
vi.stubGlobal('onMounted', onMounted)
vi.stubGlobal('onUnmounted', onUnmounted)
vi.stubGlobal('useI18n', () => ({ t: (key: string) => key }))
vi.stubGlobal('useLocalePath', () => (to: unknown) => to)
vi.stubGlobal('useRouter', () => ({ push: routerPush }))
vi.stubGlobal('useRoute', () => routeObj)

const mountBar = () =>
  mount(AkSearchBar, {
    attachTo: document.body,
    global: {
      stubs: {
        NuxtLink: RouterLinkStub,
        FormOverheidButton: {
          template: '<button @click="$emit(\'click\')">{{ label }}</button>',
          props: ['label'],
          emits: ['click'],
        },
      },
    },
  })

describe('AkSearchBar', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    routerPush.mockClear()
    suggestionsMock.mockReset()
    routeObj.query = {}
  })

  it('shows page-title suggestions linking into the Algoritmekader', async () => {
    suggestionsMock.mockResolvedValue([
      { title: 'Impact Assessment Mensenrechten en Algoritmes', path: '/IAMA' },
      { title: 'Algoritmekader', path: '/index' },
    ])
    const wrapper = mountBar()

    const input = wrapper.get('input')
    await input.trigger('focus')
    await input.setValue('iama')
    vi.advanceTimersByTime(250)
    await flushPromises()

    expect(suggestionsMock).toHaveBeenCalledWith('iama')
    const links = wrapper.findAllComponents(RouterLinkStub)
    expect(links.map((link) => link.props('to'))).toEqual([
      '/algoritmekader/IAMA',
      '/algoritmekader',
    ])
    expect(wrapper.get('[role="listbox"]').text()).toContain(
      'Impact Assessment Mensenrechten en Algoritmes'
    )
    wrapper.unmount()
  })

  it('asks for no suggestions below three characters', async () => {
    const wrapper = mountBar()

    await wrapper.get('input').setValue('ia')
    vi.advanceTimersByTime(250)
    await flushPromises()

    expect(suggestionsMock).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('Enter opens the results page with the trimmed query', async () => {
    suggestionsMock.mockResolvedValue([])
    const wrapper = mountBar()

    const input = wrapper.get('input')
    await input.setValue('  bias ')
    await input.trigger('keyup.enter')

    expect(routerPush).toHaveBeenCalledWith({
      path: '/algoritmekader/zoeken',
      query: { q: 'bias' },
    })
    wrapper.unmount()
  })

  it('the button searches too, but not for a single character', async () => {
    const wrapper = mountBar()

    await wrapper.get('input').setValue('a')
    await wrapper.get('button').trigger('click')
    expect(routerPush).not.toHaveBeenCalled()

    await wrapper.get('input').setValue('iama')
    await wrapper.get('button').trigger('click')
    expect(routerPush).toHaveBeenCalledOnce()
    wrapper.unmount()
  })

  it('prefills the input from the q query parameter', () => {
    routeObj.query = { q: 'transparantie' }
    const wrapper = mountBar()

    expect((wrapper.get('input').element as HTMLInputElement).value).toBe(
      'transparantie'
    )
    wrapper.unmount()
  })
})
