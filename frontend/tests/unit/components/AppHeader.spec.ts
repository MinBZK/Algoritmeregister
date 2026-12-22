import { describe, it, expect, vi } from 'vitest'
import { mount, RouterLinkStub } from '@vue/test-utils'

import AppHeader from '../../../app/components/views/AppHeader.vue'

// Nuxt auto-imports these at build time; vitest needs them as globals.
vi.stubGlobal('computed', computed)
vi.stubGlobal('ref', ref)
vi.stubGlobal('nextTick', nextTick)
// watch is stubbed to a no-op (as the composable specs do): the toggle and
// Escape paths mutate `menuExpanded` directly, so they stay deterministic
// without the focus-into-nav watcher firing (that behaviour needs a live
// keyboard pass — anchor focus is unreliable under happy-dom).
vi.stubGlobal('watch', () => {})
vi.stubGlobal('useI18n', () => ({ t: (key: string) => key }))
vi.stubGlobal('useLocalePath', () => (to: unknown) => to)
vi.stubGlobal('useRoute', () => ({ name: 'index___nl' }))

const mountHeader = () =>
  mount(AppHeader, {
    attachTo: document.body,
    global: {
      stubs: { NuxtLink: RouterLinkStub },
    },
  })

describe('AppHeader mobile menu', () => {
  it('starts closed so hydration does not flash the menu open (#4)', () => {
    const wrapper = mountHeader()
    const button = wrapper.get('button[aria-controls="nav"]')

    expect(button.attributes('aria-expanded')).toBe('false')
    expect(wrapper.get('#nav').classes()).toContain('header__nav--closed')
  })

  it('opens on toggle and reflects it in aria-expanded', async () => {
    const wrapper = mountHeader()
    const button = wrapper.get('button[aria-controls="nav"]')

    await button.trigger('click')

    expect(button.attributes('aria-expanded')).toBe('true')
    expect(wrapper.get('#nav').classes()).not.toContain('header__nav--closed')
  })

  it('closes again on a second toggle', async () => {
    const wrapper = mountHeader()
    const button = wrapper.get('button[aria-controls="nav"]')

    await button.trigger('click')
    await button.trigger('click')

    expect(button.attributes('aria-expanded')).toBe('false')
    expect(wrapper.get('#nav').classes()).toContain('header__nav--closed')
  })

  it('Escape closes the menu and returns focus to the toggle (#4)', async () => {
    const wrapper = mountHeader()
    const button = wrapper.get('button[aria-controls="nav"]')

    await button.trigger('click')
    await wrapper.trigger('keydown', { key: 'Escape' })

    expect(button.attributes('aria-expanded')).toBe('false')
    expect(document.activeElement).toBe(button.element)
  })

  it('Escape is a no-op when the menu is already closed', async () => {
    const wrapper = mountHeader()
    const button = wrapper.get('button[aria-controls="nav"]')

    await wrapper.trigger('keydown', { key: 'Escape' })

    expect(button.attributes('aria-expanded')).toBe('false')
  })
})

describe('AppHeader active nav link', () => {
  // useRoute() is stubbed to { name: 'index___nl' }, which is in the Home
  // item's highlightOnRoutes, so exactly the Home link should be current.
  it('marks exactly the active nav link with aria-current="page" (#5)', () => {
    const wrapper = mountHeader()

    const current = wrapper.findAll('[aria-current="page"]')
    expect(current).toHaveLength(1)
    expect(wrapper.get('li.active a').attributes('aria-current')).toBe('page')
  })

  it('does not mark any inactive nav link as current (#5, pitfall 4)', () => {
    const wrapper = mountHeader()

    wrapper.findAll('li:not(.active) a').forEach((link) => {
      expect(link.attributes('aria-current')).not.toBe('page')
    })
  })
})

describe('AppHeader Algoritmekader links', () => {
  it('the new integrated AK link is locale-prefixed via localePath, unlike the old link', () => {
    vi.stubGlobal('useLocalePath', () => (to: string) => `/nl${to}`)
    const wrapper = mountHeader()

    const akNavLinks = wrapper
      .findAllComponents(RouterLinkStub)
      .filter((c) => c.props('to') === '/nl/algoritmekader')
    expect(akNavLinks).toHaveLength(1)
  })
})
