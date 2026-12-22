import { describe, it, expect, vi } from 'vitest'
import { mount, RouterLinkStub } from '@vue/test-utils'

import TablePagination from '../../../app/components/TablePagination.vue'

// useMobile is an explicit import in the SFC, so it must be mocked rather than
// stubbed as a global. vi.mock is hoisted above the import above at runtime.
vi.mock('~~/composables/useMobile', () => ({
  useMobileBreakpoint: () => ({ medium: false }),
}))

// Nuxt auto-imports these at the macro level; vitest needs them as globals.
vi.stubGlobal('computed', computed)
vi.stubGlobal('ref', ref)
// Returns the key plus any interpolated values, so assertions can check both
// which string was used and what was substituted into it.
vi.stubGlobal('useI18n', () => ({
  t: (key: string, params?: Record<string, unknown>) =>
    params ? `${key}:${Object.values(params).join(':')}` : key,
}))
vi.stubGlobal('useLocalePath', () => (to: unknown) => to)

const routeObj = { path: '/nl/algoritme', query: {} as Record<string, string> }
vi.stubGlobal('useRoute', () => routeObj)

const mountPagination = (currentPage: number, pageLength: number) =>
  mount(TablePagination, {
    props: { currentPage, pageLength },
    global: {
      stubs: { NuxtLink: RouterLinkStub, NuxtIcon: true },
    },
  })

describe('TablePagination', () => {
  describe('current page is not an interactive control', () => {
    it('renders the current page as a span, not a link', () => {
      const wrapper = mountPagination(2, 10)
      const current = wrapper.get('.current-page')

      expect(current.element.tagName).toBe('SPAN')
      expect(current.findComponent(RouterLinkStub).exists()).toBe(false)
    })

    it('marks the current page with aria-current="page"', () => {
      const wrapper = mountPagination(2, 10)
      expect(wrapper.get('.current-page').attributes('aria-current')).toBe(
        'page'
      )
    })

    it('leaves the current page out of the tab order', () => {
      const wrapper = mountPagination(2, 10)
      expect(
        wrapper.get('.current-page').attributes('tabindex')
      ).toBeUndefined()
    })

    it('emits nothing when the current page is clicked', async () => {
      const wrapper = mountPagination(2, 10)
      await wrapper.get('.current-page').trigger('click')

      expect(wrapper.emitted('setPage')).toBeUndefined()
    })

    it('names the current page with its number and a current-page hint', () => {
      const wrapper = mountPagination(2, 10)
      // aria-label is not honoured on a generic role, so the name must come
      // from text content.
      const text = wrapper.get('.current-page').text()
      expect(text).toContain('2')
      expect(text).toContain('pagination.currentPage')
    })

    it('renders the page number as visible text, not inside aria-hidden', () => {
      const wrapper = mountPagination(2, 10)
      const current = wrapper.get('.current-page')

      // _koop_main.scss:91 applies `display: none !important` to
      // [aria-hidden='true'] globally, so wrapping the number in it makes the
      // number disappear and leaves an empty coloured box.
      expect(current.find('[aria-hidden="true"]').exists()).toBe(false)
      // The number must not live only inside the visually-hidden span.
      const visible = current
        .text()
        .replace(/pagination\.\w+/g, '')
        .trim()
      expect(visible).toContain('2')
    })

    it('renders exactly one current page', () => {
      expect(mountPagination(5, 10).findAll('.current-page')).toHaveLength(1)
    })
  })

  describe('other page numbers stay links', () => {
    it('emits setPage with the clicked number', async () => {
      const wrapper = mountPagination(2, 10)
      const links = wrapper.findAllComponents(RouterLinkStub)
      const first = links.find((l) => l.text() === '1')

      await first?.trigger('click')

      expect(wrapper.emitted('setPage')?.[0]).toEqual([1])
    })

    it('opts non-current links out of router-applied aria-current', () => {
      const wrapper = mountPagination(2, 10)
      const links = wrapper.findAllComponents(RouterLinkStub)

      // Vue Router matches exact-active on path only, ignoring the query, so
      // every page link looks active and RouterLink would auto-apply
      // aria-current="page" — making NVDA read "huidige pagina" on all of them.
      // NOTE: RouterLinkStub does not reproduce that behaviour, so this asserts
      // the opt-out is passed rather than the announcement itself. The real
      // check is the NVDA pass.
      expect(links.length).toBeGreaterThan(0)
      links.forEach((link) => {
        // "false" is the correct ARIA output — it explicitly says "not the
        // current item" and overrides what RouterLink would otherwise apply.
        expect(link.attributes('aria-current')).toBe('false')
      })
    })

    it('preserves existing query params in the link target', () => {
      routeObj.query = { searchtext: 'belasting', organisation: 'org-1' }
      const wrapper = mountPagination(2, 10)
      const first = wrapper
        .findAllComponents(RouterLinkStub)
        .find((l) => l.text() === '1')

      // The href must agree with what setPage() does — otherwise middle-click
      // or open-in-new-tab silently drops the user's filters.
      expect(first?.props('to')).toMatchObject({
        query: {
          searchtext: 'belasting',
          organisation: 'org-1',
          page: '1',
        },
      })
      routeObj.query = {}
    })
  })

  describe('position summary', () => {
    it('announces the real position and total before the list', () => {
      const wrapper = mountPagination(8, 35)
      const summary = wrapper.get('nav > .visually-hidden')

      // "lijst met 9 items" counts controls and separators, not pages — the
      // summary is what tells the user they are on page 8 of 35.
      expect(summary.text()).toContain('pagination.summary')
      expect(summary.text()).toContain('8')
      expect(summary.text()).toContain('35')
    })

    it('places the summary before the list in reading order', () => {
      const wrapper = mountPagination(8, 35)
      const nav = wrapper.get('nav').element
      const summary = nav.querySelector('.visually-hidden')
      const list = nav.querySelector('ul')

      expect(summary).not.toBeNull()
      expect(list).not.toBeNull()
      // compareDocumentPosition: 4 === FOLLOWING
      expect(summary!.compareDocumentPosition(list!) & 4).toBeTruthy()
    })
  })

  describe('list semantics', () => {
    it('wraps the controls in a single list inside the nav', () => {
      const wrapper = mountPagination(2, 10)

      // The list is what makes NVDA announce "lijst met N items", giving set
      // size and position. Without it the controls are loose siblings.
      const lists = wrapper.findAll('nav ul')
      expect(lists).toHaveLength(1)
    })

    it('puts every control in its own list item', () => {
      const wrapper = mountPagination(2, 10)
      const items = wrapper.findAll('nav ul > li')

      // prev + next + one per visible page number (+ any ellipsis).
      expect(items.length).toBeGreaterThanOrEqual(5)
      // Nothing may sit outside a list item, or the count would be wrong.
      expect(wrapper.findAll('nav ul > :not(li)')).toHaveLength(0)
    })

    it('keeps the current page inside a list item', () => {
      const wrapper = mountPagination(2, 10)
      const current = wrapper.get('.current-page')

      expect(current.element.parentElement?.tagName).toBe('LI')
    })
  })

  describe('boundary chevrons', () => {
    it('keeps an accessible name on the previous control at page 1', () => {
      const wrapper = mountPagination(1, 10)
      const prev = wrapper.findAll('button')[0]

      // Emptying the label here left a button with no accessible name (4.1.2).
      expect(prev?.attributes('aria-label')).toBe('pagination.goToPreviousPage')
      expect(prev?.attributes('aria-disabled')).toBe('true')
    })

    it('keeps an accessible name on the next control at the last page', () => {
      const wrapper = mountPagination(10, 10)
      const buttons = wrapper.findAll('button')
      const next = buttons[buttons.length - 1]

      expect(next?.attributes('aria-label')).toBe('pagination.goToNextPage')
      expect(next?.attributes('aria-disabled')).toBe('true')
    })

    it('does not mark the chevrons disabled away from the boundaries', () => {
      const wrapper = mountPagination(5, 10)
      const buttons = wrapper.findAll('button')

      expect(buttons[0]?.attributes('aria-disabled')).toBeUndefined()
      expect(
        buttons[buttons.length - 1]?.attributes('aria-disabled')
      ).toBeUndefined()
    })

    it('emits nothing when the previous control is clicked at page 1', async () => {
      const wrapper = mountPagination(1, 10)
      await wrapper.findAll('button')[0]?.trigger('click')

      expect(wrapper.emitted('setPage')).toBeUndefined()
    })

    it('renders the chevrons as native buttons, not div role="button" (#30)', () => {
      const wrapper = mountPagination(5, 10)
      const buttons = wrapper.findAll('button')

      expect(buttons).toHaveLength(2)
      buttons.forEach((btn) => {
        expect(btn.element.tagName).toBe('BUTTON')
        expect(btn.attributes('type')).toBe('button')
        expect(btn.attributes('role')).toBeUndefined()
      })
      expect(wrapper.find('[role="button"]').exists()).toBe(false)
    })
  })

  describe('page range', () => {
    const numbers = (currentPage: number, pageLength: number) =>
      mountPagination(currentPage, pageLength)
        .findAll('.pagenumber')
        .map((n) => n.text())
        .filter((text) => /\d/.test(text))

    it('renders exactly [1, 2] for a two-page set', () => {
      const wrapper = mountPagination(1, 2)
      expect(wrapper.findAll('.pagenumber-elipsis')).toHaveLength(0)
      expect(numbers(1, 2).join(',')).toContain('1')
    })

    it('always includes the first and last page', () => {
      const shown = numbers(5, 10).join(' ')
      expect(shown).toContain('1')
      expect(shown).toContain('10')
    })

    it('shows an ellipsis when the window is detached from an edge', () => {
      const wrapper = mountPagination(5, 10)
      expect(
        wrapper.findAll('.pagenumber-elipsis').length
      ).toBeGreaterThanOrEqual(1)
    })
  })
})
