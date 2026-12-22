import { test, expect, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

// Contrast in beide thema's, zelf gemeten en niet via axe: die kan op de
// volledige weergave de achtergrond van bijna elk tekstelement niet bepalen,
// doordat de vulregel eroverheen ligt.

const FULLPAGE = '/nl/algoritmekader/assistent'

// Opmaak die in een antwoord kan voorkomen, zelf ingehangen zodat de test
// geen draaiende backend nodig heeft.
const MARKDOWN = `
  <h2>Kop twee</h2>
  <h3>Kop drie</h3>
  <p>Tekst met een <a href="/nl/algoritme">link</a> en <code>inline code</code>.</p>
  <pre>kale pre-tekst</pre>
  <table><thead><tr><th>Kop</th></tr></thead><tbody><tr><td>cel</td></tr></tbody></table>
  <blockquote>Een citaat.</blockquote>
`

// Meten tijdens de themawissel geeft tussenkleuren en dus valse fouten.
async function settle(page: Page) {
  await page.waitForFunction(
    () =>
      document
        .getAnimations()
        .filter((a) => a.constructor.name === 'CSSTransition')
        .every((a) => a.playState === 'finished'),
    null,
    { timeout: 5_000 }
  )
}

type Row = { name: string; fg: string; bg: string; ratio: number; min: number }

async function injectMarkdown(page: Page) {
  await page.evaluate((html) => {
    document
      .querySelectorAll('#webchat [data-a11y-fixture]')
      .forEach((n) => n.remove())
    const host =
      document.querySelector('#webchat .bot .markdown-body') ??
      (() => {
        const log = document.querySelector('#webchat [role="log"]')!
        const bubble = document.createElement('div')
        bubble.className = 'bot'
        bubble.innerHTML = '<div class="markdown-body"></div>'
        log.appendChild(bubble)
        return bubble.firstElementChild!
      })()
    const block = document.createElement('div')
    block.setAttribute('data-a11y-fixture', '')
    block.innerHTML = html
    host.appendChild(block)
  }, MARKDOWN)
}

// Canvas rekent oklch() en doorzichtige lagen om naar wat er echt geschilderd
// wordt.
async function contrast(page: Page): Promise<Row[]> {
  return page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = 1
    const ctx = canvas.getContext('2d', { willReadFrequently: true })!
    const toRgba = (css: string) => {
      ctx.clearRect(0, 0, 1, 1)
      ctx.fillStyle = '#000'
      ctx.fillStyle = css
      ctx.fillRect(0, 0, 1, 1)
      const d = ctx.getImageData(0, 0, 1, 1).data
      return [d[0], d[1], d[2], d[3] / 255] as const
    }
    const channel = (c: number) => {
      const v = c / 255
      return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)
    }
    const luminance = (c: readonly number[]) =>
      0.2126 * channel(c[0]) + 0.7152 * channel(c[1]) + 0.0722 * channel(c[2])
    const flatten = (top: readonly number[], under: readonly number[]) =>
      [0, 1, 2].map((i) => top[i] * top[3] + under[i] * (1 - top[3]))
    const surfaceBehind = (el: Element) => {
      const layers: (readonly number[])[] = []
      let node: Element | null = el
      while (node) {
        const c = toRgba(getComputedStyle(node).backgroundColor)
        if (c[3] > 0) {
          layers.push(c)
          if (c[3] === 1) break
        }
        node = node.parentElement
      }
      let out: number[] = [255, 255, 255]
      for (let i = layers.length - 1; i >= 0; i--) out = flatten(layers[i], out)
      return out
    }
    const hex = (c: readonly number[]) =>
      '#' + c.map((v) => Math.round(v).toString(16).padStart(2, '0')).join('')

    // Aparte meting: de placeholder erft de tekstkleur niet.
    const placeholder: [string, string, string][] = [
      ['placeholder', '#webchat #chat-textarea', '::placeholder'],
    ]

    const targets: [string, string][] = [
      // De bundel zet hier inline opacity .9 op de blauwe kop.
      ['ondertitel', '#webchat .widget-subtitle'],
      ['kop h2', '#webchat [data-a11y-fixture] h2'],
      ['kop h3', '#webchat [data-a11y-fixture] h3'],
      ['alinea', '#webchat [data-a11y-fixture] p'],
      ['link', '#webchat [data-a11y-fixture] a'],
      ['inline code', '#webchat [data-a11y-fixture] code'],
      ['pre', '#webchat [data-a11y-fixture] pre'],
      ['tabelkop', '#webchat [data-a11y-fixture] th'],
      ['tabelcel', '#webchat [data-a11y-fixture] td'],
      ['citaat', '#webchat [data-a11y-fixture] blockquote'],
      ['invoerveld', '#webchat #chat-textarea'],
    ]

    const all: [string, string, string?][] = [...targets, ...placeholder]

    return all.flatMap(([name, selector, pseudo]) => {
      const el = document.querySelector(selector)
      if (!el) return []
      const cs = getComputedStyle(el, pseudo)
      const own = getComputedStyle(el)
      const fg = toRgba(cs.color).slice() as number[]
      // Bij een pseudo-element tellen beide opacities; bij het element zelf
      // is cs === own en zou vermenigvuldigen de waarde kwadrateren.
      fg[3] *= pseudo
        ? parseFloat(cs.opacity) * parseFloat(own.opacity)
        : parseFloat(cs.opacity)
      const bg = surfaceBehind(el)
      const painted = flatten(fg, bg)
      const size = parseFloat(cs.fontSize)
      const large =
        size >= 24 || (size >= 18.66 && parseInt(cs.fontWeight, 10) >= 700)
      const lp = luminance(painted)
      const lb = luminance(bg)
      return [
        {
          name,
          fg: hex(painted),
          bg: hex(bg),
          ratio:
            Math.round(
              ((Math.max(lp, lb) + 0.05) / (Math.min(lp, lb) + 0.05)) * 100
            ) / 100,
          min: large ? 3 : 4.5,
        },
      ]
    })
  })
}

function assertReadable(rows: Row[], label: string) {
  // Anders slaagt de test geruisloos als er niets gemeten is.
  expect(rows.length, `${label}: niets gemeten`).toBeGreaterThanOrEqual(10)
  const failed = rows.filter((r) => r.ratio < r.min)
  const report = failed
    .map((r) => `  ${r.name}: ${r.fg} op ${r.bg} = ${r.ratio} (min ${r.min})`)
    .join('\n')
  expect(failed, `${label}:\n${report}`).toEqual([])
}

test('volledige gespreksweergave: leesbaar in lichte en donkere modus', async ({
  page,
}) => {
  await page.goto(FULLPAGE)
  await expect(page.locator('#webchat')).toHaveCount(1)
  await expect(page.locator('#chat-textarea')).toBeVisible({ timeout: 20_000 })
  // De volledige weergave begint zonder berichten; de opmaak van IDA geldt
  // alleen in een echt antwoord.
  await page.locator('#chat-textarea').fill('Wat is een algoritme?')
  await page.locator('#chat-textarea').press('Enter')
  await expect(page.locator('#webchat .bot .markdown-body')).toBeVisible({
    timeout: 60_000,
  })
  await settle(page)

  await injectMarkdown(page)
  assertReadable(await contrast(page), 'volledige weergave, licht')

  // Via het echte menu, de route die een bezoeker ook neemt.
  await page.getByRole('button', { name: 'Toegankelijkheid' }).click()
  await page
    .locator('#accessibility-menu-panel [data-menu-item]')
    .first()
    .click()
  await expect(page.locator('#webchat.dark')).toHaveCount(1)
  await settle(page)

  await injectMarkdown(page)
  assertReadable(await contrast(page), 'volledige weergave, donker')
})

test('zwevend chatvenster: leesbaar in lichte en donkere modus', async ({
  page,
}) => {
  await page.goto('/nl')
  await page.locator('#chat-widget-trigger').click()
  await expect(page.locator('#chat-textarea')).toBeVisible({ timeout: 20_000 })
  await settle(page)

  await injectMarkdown(page)
  assertReadable(await contrast(page), 'chatvenster, licht')

  // Het venster heeft zelf geen themamenu; een bezoeker komt hier binnen met
  // een keuze uit de volledige weergave. Via de opslag en niet via
  // classList: dat laatste rendert het invoerveld anders en meet te gunstig.
  await page.evaluate(() => localStorage.setItem('vueuse-color-scheme', 'dark'))
  await page.reload()
  await expect(page.locator('#webchat.dark')).toHaveCount(1, {
    timeout: 20_000,
  })
  await expect(page.locator('#chat-widget-trigger')).toBeVisible({
    timeout: 20_000,
  })
  await page.locator('#chat-widget-trigger').click()
  await expect(page.locator('#chat-textarea')).toBeVisible({ timeout: 20_000 })
  await settle(page)

  await injectMarkdown(page)
  assertReadable(await contrast(page), 'chatvenster, donker')
})

// De keuze blijft staan, en een donker besturingssysteem verandert de
// standaard niet.
test.describe('thema-voorkeur', () => {
  test.use({ colorScheme: 'dark' })

  async function toggleTheme(page: Page) {
    await page.getByRole('button', { name: 'Toegankelijkheid' }).click()
    await page
      .locator('#accessibility-menu-panel [data-menu-item]')
      .first()
      .click()
  }

  test('start licht op een donker systeem en onthoudt daarna de keuze', async ({
    page,
  }) => {
    await page.goto(FULLPAGE)
    await expect(page.locator('#chat-textarea')).toBeVisible({
      timeout: 20_000,
    })

    // De site heeft geen donkere modus.
    await expect(page.locator('#webchat.dark')).toHaveCount(0)

    await toggleTheme(page)
    await expect(page.locator('#webchat.dark')).toHaveCount(1)

    await page.reload()
    await expect(page.locator('#chat-textarea')).toBeVisible({
      timeout: 20_000,
    })
    await expect(page.locator('#webchat.dark')).toHaveCount(1)

    // Het venster heeft geen eigen schakelaar en moet de keuze dus overnemen.
    await page.goto('/nl')
    await expect(page.locator('#chat-widget-trigger')).toBeVisible({
      timeout: 20_000,
    })
    await expect(page.locator('#webchat.dark')).toHaveCount(1)

    // En terug.
    await page.goto(FULLPAGE)
    await expect(page.locator('#chat-textarea')).toBeVisible({
      timeout: 20_000,
    })
    await toggleTheme(page)
    await expect(page.locator('#webchat.dark')).toHaveCount(0)
    await page.reload()
    await expect(page.locator('#chat-textarea')).toBeVisible({
      timeout: 20_000,
    })
    await expect(page.locator('#webchat.dark')).toHaveCount(0)
  })
})

// Drie knoppen in de zijbalk schilderden bij :focus-visible niets.
test('elke knop in de zijbalk toont focus', async ({ page }) => {
  await page.goto(FULLPAGE)
  await expect(page.locator('#chat-textarea')).toBeVisible({ timeout: 20_000 })
  await page.keyboard.press('Tab') // toetsenbordmodus, anders geldt :focus-visible niet
  await settle(page)

  const zonder = await page.evaluate(
    (namen) => {
      const uit: string[] = []
      for (const naam of namen) {
        const btn = [...document.querySelectorAll('#webchat button')].find(
          (e) =>
            (e.getAttribute('aria-label') || e.textContent || '')
              .trim()
              .startsWith(naam)
        ) as HTMLElement | undefined
        if (!btn) {
          uit.push(`${naam} (knop niet gevonden)`)
          continue
        }
        btn.focus()
        const cs = getComputedStyle(btn)
        const voor = getComputedStyle(btn, '::before')
        const na = getComputedStyle(btn, '::after')
        const outline =
          cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0
        const schaduw =
          cs.boxShadow !== 'none' &&
          !/^(rgba\(0, 0, 0, 0\) 0px 0px 0px 0px(, )?)+$/.test(cs.boxShadow)
        const pseudo = [voor, na].some(
          (x) =>
            x.content !== 'none' &&
            parseFloat(x.borderTopWidth) > 0 &&
            x.borderTopStyle !== 'none'
        )
        if (!(outline || schaduw || pseudo)) uit.push(naam)
      }
      return uit
    },
    [
      'Nieuw gesprek',
      'Alle gesprekken verwijderen',
      'Zijbalk in-/uitschakelen',
      'Toegankelijkheid',
    ]
  )

  expect(zonder, `zonder focusindicator: ${zonder.join(', ')}`).toEqual([])
})

// De sitebrede axe-sweep ziet alleen de gesloten widget; het venster zelf is
// nooit door een volledige regelset gehaald.
for (const donker of [false, true]) {
  test(`axe over het geopende venster, ${donker ? 'donker' : 'licht'}`, async ({
    page,
  }) => {
    if (donker) {
      await page.goto('/nl')
      await page.evaluate(() =>
        localStorage.setItem('vueuse-color-scheme', 'dark')
      )
      await page.reload()
    } else {
      await page.goto('/nl')
    }
    await page.locator('#chat-widget-trigger').click()
    await expect(page.locator('#chat-textarea')).toBeVisible({
      timeout: 20_000,
    })
    await expect(page.locator('#webchat.dark')).toHaveCount(donker ? 1 : 0)
    await settle(page)

    const { violations } = await new AxeBuilder({ page })
      .include('#webchat')
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
      .analyze()

    const samenvatting = violations
      .map(
        (v) =>
          `  ${v.id} [${v.impact}] ×${v.nodes.length} — ${v.help}\n` +
          v.nodes
            .slice(0, 2)
            .map((n) => `      ${n.target.join(' ')}`)
            .join('\n')
      )
      .join('\n')
    expect(
      violations,
      `venster ${donker ? 'donker' : 'licht'}:\n${samenvatting}`
    ).toEqual([])
  })
}
