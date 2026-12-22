import { describe, it, expect, vi, beforeEach } from 'vitest'

type Directive = {
  mounted: (el: HTMLElement) => void
  updated: (el: HTMLElement) => void
}

const push = vi.fn()
let directive: Directive

vi.stubGlobal('defineNuxtPlugin', (fn: (app: unknown) => void) => fn)
vi.stubGlobal('useLocalePath', () => (path: string) => `/nl${path}`)

const plugin = (await import('../../../app/plugins/internal-links'))
  .default as (app: unknown) => void

plugin({
  $router: { push },
  $i18n: { t: () => '(opent in nieuw tabblad)' },
  vueApp: {
    directive: (_name: string, value: Directive) => (directive = value),
  },
})

function container(html: string) {
  const el = document.createElement('div')
  el.innerHTML = html
  return el
}

function click(href: string, attributes: Record<string, string> = {}) {
  const container = document.createElement('div')
  const anchor = document.createElement('a')
  anchor.setAttribute('href', href)
  Object.entries(attributes).forEach(([key, value]) =>
    anchor.setAttribute(key, value)
  )
  container.appendChild(anchor)
  directive.mounted(container)

  const event = new MouseEvent('click', {
    bubbles: true,
    cancelable: true,
    button: 0,
  })
  anchor.dispatchEvent(event)
  return event
}

beforeEach(() => push.mockClear())

describe('v-internal-links', () => {
  it('routes an internal page link through the router', () => {
    const event = click('/nl/footer/api')

    expect(event.defaultPrevented).toBe(true)
    expect(push).toHaveBeenCalledWith('/nl/footer/api')
  })

  it('adds the locale to a locale-agnostic link', () => {
    click('/algoritmekader/onderwerpen')

    expect(push).toHaveBeenCalledWith('/nl/algoritmekader/onderwerpen')
  })

  it('lets a PDF from the media library load as a normal link', () => {
    const event = click('/api/media/uploads/handreiking.pdf')

    expect(event.defaultPrevented).toBe(false)
    expect(push).not.toHaveBeenCalled()
  })

  it('leaves external links alone', () => {
    const event = click('https://aienalgoritmes.pleio.nl/attachment/entity/x')

    expect(event.defaultPrevented).toBe(false)
    expect(push).not.toHaveBeenCalled()
  })

  it('leaves links that open in a new tab alone', () => {
    const event = click('/nl/footer/api', { target: '_blank' })

    expect(event.defaultPrevented).toBe(false)
    expect(push).not.toHaveBeenCalled()
  })
})

describe('v-internal-links new-tab notice', () => {
  it('tells screen readers that a link opens a new tab', () => {
    const el = container(
      '<p>Lees de <a href="/api/media/x.pdf" target="_blank">Handreiking (PDF)</a>.</p>'
    )
    directive.mounted(el)

    const anchor = el.querySelector('a')!
    expect(anchor.textContent).toBe(
      'Handreiking (PDF) (opent in nieuw tabblad)'
    )
    expect(anchor.querySelector('span')!.className).toContain('visually-hidden')
  })

  it('leaves links in the same tab alone', () => {
    const el = container('<a href="/nl/footer/api">API</a>')
    directive.mounted(el)

    expect(el.querySelector('a')!.textContent).toBe('API')
  })

  it('adds the notice once, also after an update', () => {
    const el = container('<a href="https://example.org" target="_blank">x</a>')
    directive.mounted(el)
    directive.updated(el)

    expect(el.querySelectorAll('.new-tab-notice')).toHaveLength(1)
  })

  it('announces links in content that replaced the old content', () => {
    const el = container('<a href="/nl">oud</a>')
    directive.mounted(el)
    el.innerHTML = '<a href="https://example.org" target="_blank">nieuw</a>'
    directive.updated(el)

    expect(el.querySelector('a')!.textContent).toBe(
      'nieuw (opent in nieuw tabblad)'
    )
  })
})
