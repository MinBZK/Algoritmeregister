import { describe, it, expect, vi } from 'vitest'

vi.stubGlobal('defineNitroPlugin', (fn: unknown) => fn)

const { default: plugin, stripContentNonce } =
  await import('../../../server/plugins/strip-content-nonce')

type RenderHtml = {
  head: string[]
  body: string[]
  bodyPrepend: string[]
  bodyAppend: string[]
}

type Hook = (html?: RenderHtml) => void

function runRender(html: RenderHtml): RenderHtml {
  const hooks: Record<string, Hook[]> = {}
  const add = (name: string, fn: Hook) => {
    hooks[name] = [...(hooks[name] ?? []), fn]
  }
  const nitroApp = { hooks: { hook: add, hookOnce: add } }
  ;(plugin as unknown as (app: typeof nitroApp) => void)(nitroApp)
  add('render:html', (page) => {
    for (const part of ['head', 'body', 'bodyPrepend', 'bodyAppend'] as const) {
      page![part] = page![part].map((s) =>
        s.replace(/<script\b/g, '<script nonce="abc"')
      )
    }
  })
  for (const fn of hooks['request'] ?? []) fn()
  for (const fn of hooks['render:html'] ?? []) fn(html)
  return html
}

describe('stripContentNonce', () => {
  it('takes the nonce off a script that arrived through v-html', () => {
    expect(
      stripContentNonce(
        '<div id="__nuxt"><p>x</p><script nonce="abc">alert(1)</script></div>'
      )
    ).toBe('<div id="__nuxt"><p>x</p><script>alert(1)</script></div>')
  })

  it('also from an external script, a style and a link', () => {
    expect(
      stripContentNonce(
        '<script src="https://evil.example/x.js" nonce="abc"></script>' +
          '<style nonce="abc">p{}</style><link rel="stylesheet" nonce="abc" href="/x.css">'
      )
    ).toBe(
      '<script src="https://evil.example/x.js"></script>' +
        '<style>p{}</style><link rel="stylesheet" href="/x.css">'
    )
  })

  it('does not touch the same text outside a tag or a data-nonce attribute', () => {
    const html = '<p>nonce="abc"</p><div data-nonce="abc">x</div>'

    expect(stripContentNonce(html)).toBe(html)
  })
})

describe('strip-content-nonce plugin', () => {
  it('runs after a nonce stamper registered later, and strips the app body only', () => {
    const html = runRender({
      head: ['<script type="module" src="/_nuxt/entry.js"></script>'],
      bodyPrepend: [],
      body: ['<div id="__nuxt"><script>alert(1)</script></div>'],
      bodyAppend: [
        '<script>window.__NUXT__={}</script>',
        '<script type="application/json" id="__NUXT_DATA__">[]</script>',
      ],
    })

    expect(html.body).toEqual([
      '<div id="__nuxt"><script>alert(1)</script></div>',
    ])
    expect(html.head[0]).toContain('nonce="abc"')
    expect(html.bodyAppend.every((part) => part.includes('nonce="abc"'))).toBe(
      true
    )
  })
})
