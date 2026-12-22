import { describe, it, expect, vi, beforeEach } from 'vitest'

const hooks: Record<string, () => void> = {}
let enabled = true
const stored = new Map<string, string>()

// Node's eigen localStorage overschaduwt hier die van happy-dom, zonder methodes.
vi.stubGlobal('localStorage', {
  getItem: (key: string) => stored.get(key) ?? null,
  setItem: (key: string, value: string) => stored.set(key, value),
})

vi.stubGlobal('defineNuxtPlugin', (fn: (app: unknown) => void) => fn)
vi.stubGlobal('useRuntimeConfig', () => ({
  public: { assistantEnabled: enabled },
}))

const plugin = (await import('../../../app/plugins/ida-widget'))
  .default as (app: { hook: (name: string, fn: () => void) => void }) => void
const { startIdaWidget, idaColorSchemeKey } =
  await import('../../../app/utils/ida-widget')

const config = {
  assistant_available: true,
  welcome_message: 'Hallo!',
  max_input_length: 1000,
}

// IDA laadt als script; hier staat window.IDA klaar zodra het script "laadt".
function serveBundle(start = vi.fn()) {
  vi.spyOn(document.head, 'appendChild').mockImplementation((node) => {
    window.IDA = { start, open: vi.fn() }
    ;(node as HTMLScriptElement).onload?.(new Event('load'))
    return node
  })
  return start
}

beforeEach(() => {
  vi.restoreAllMocks()
  delete window.IDA
  stored.clear()
  Object.keys(hooks).forEach((key) => {
    // eslint-disable-next-line @typescript-eslint/no-dynamic-delete
    delete hooks[key]
  })
})

describe('ida-widget plugin', () => {
  it('starts IDA once the app is up', () => {
    enabled = true
    plugin({ hook: (name, fn) => (hooks[name] = fn) })
    expect(hooks['app:mounted']).toBeTypeOf('function')
  })

  it('does nothing when the flag is off', () => {
    enabled = false
    plugin({ hook: (name, fn) => (hooks[name] = fn) })
    expect(hooks['app:mounted']).toBeUndefined()
  })
})

describe('startIdaWidget', () => {
  it('starts IDA with the settings of the register', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, json: async () => config })
    )
    const start = serveBundle()

    await startIdaWidget()

    const script = vi.mocked(document.head.appendChild).mock
      .calls[0]![0] as HTMLScriptElement
    expect(script.src).toMatch(/\/ida\/widget\.js$/)
    // Anders start IDA zelf, zonder deze instellingen.
    expect(script.dataset.start).toBe('manual')

    const settings = start.mock.calls[0]![0]
    // Zonder deze drie bewaart IDA het gesprek op de server (de standaard), of
    // in localStorage, waar het de bezoeker overleeft.
    expect(settings).toMatchObject({
      storage: 'session',
      storageKey: 'algreg:ida:conversation',
      chatUrl: '/ida/api/messages/stream',
      titleUrl: '/ida/api/title',
    })
    // Zonder inlog laat IDA 'server' zelf weg; de lijst houdt hem er expliciet uit.
    expect(settings.storageChoices).toEqual(['session', 'local'])
    // De red team vond een phishinglink en een extern logo in antwoorden.
    // Zonder allowedDomains staat IDA alleen links naar deze site toe.
    expect(settings).not.toHaveProperty('allowedDomains')
    expect(settings).not.toHaveProperty('allowedEmails')
    expect(settings).not.toHaveProperty('allowedPhoneNumbers')
    expect(settings.busyMessage).toMatch(/te druk/)
    // AI-verordening art. 50: de widget zegt dat hij AI is en kan fouten maken.
    expect(settings.widget.showDisclaimer).toBe(true)
    expect(settings.botName).toMatch(/AI/)
    expect(settings.fullPagePath).toMatch(/^\/nl\//)
    expect(settings.welcomeMessage).toBe('Hallo!')
    expect(settings.maxInputLength).toBe(1000)
    // De site heeft geen donkere modus.
    expect(settings.colorScheme).toBe('light')
  })

  it('keeps the theme the visitor chose on the full page', async () => {
    stored.set(idaColorSchemeKey, 'dark')
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, json: async () => config })
    )
    const start = serveBundle()

    await startIdaWidget()

    expect(start.mock.calls[0]![0].colorScheme).toBe('dark')
  })

  it('stays away when the assistant is off', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ ...config, assistant_available: false }),
      })
    )
    const start = serveBundle()

    await startIdaWidget()

    expect(document.head.appendChild).not.toHaveBeenCalled()
    expect(start).not.toHaveBeenCalled()
  })
})
