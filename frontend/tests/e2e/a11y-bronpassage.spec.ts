import { test, expect, type Page, type TestInfo } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import fs from 'node:fs'
import path from 'node:path'

// Een kaderpagina geopend via een bronlink van de assistent, in de drie
// toestanden van SourcePassage.vue. Handmatige checks: the internal design notes (BRON).
const WCAG_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']
const PAGE =
  '/nl/algoritmekader/voldoen-aan-wetten-en-regels/vereisten/aia-03-risicobeheersysteem'
const FOUND = `${PAGE}?bron_van=${encodeURIComponent('Het systeem voor risicobeheer moet bestaan')}&bron_tot=${encodeURIComponent('voor de gezondheid, veiligheid en grondrechten.')}#toelichting`
const MISSING = `${PAGE}?bron_van=${encodeURIComponent('Deze zin is inmiddels herschreven')}&bron_tot=${encodeURIComponent('door de redactie.')}#toelichting`

async function scanState(page: Page, testInfo: TestInfo, state: string) {
  const results = await new AxeBuilder({ page })
    .withTags(WCAG_TAGS)
    // BRON-001 FALSE_POSITIVE: overlays van de dev-server, niet in productie.
    .exclude('nuxt-devtools-frame')
    .exclude('vite-plugin-checker-error-overlay')
    .analyze()
  const outDir = path.join(process.cwd(), 'test-results', 'a11y')
  fs.mkdirSync(outDir, { recursive: true })
  fs.writeFileSync(
    path.join(outDir, `bronpassage-${state}.json`),
    JSON.stringify(results.violations, null, 2)
  )
  await testInfo.attach(`axe-bronpassage-${state}`, {
    body: JSON.stringify(results.violations, null, 2),
    contentType: 'application/json',
  })
  const summary = results.violations
    .map(
      (v) =>
        `${v.id} [${v.impact}] ×${v.nodes.length} — ${v.help}\n` +
        v.nodes
          .slice(0, 3)
          .map((n) => `    ${n.target.join(' ')}`)
          .join('\n')
    )
    .join('\n')
  return { violations: results.violations, summary }
}

async function open(page: Page, url: string) {
  await page.goto(url)
  await page.waitForLoadState('networkidle')
  await expect(page.locator('.source-passage')).toBeVisible({
    timeout: 30_000,
  })
}

const q = (start: string, end: string) =>
  `bron_van=${encodeURIComponent(start)}&bron_tot=${encodeURIComponent(end)}`
// Elke soort bron heeft een eigen pagina; het component staat in de layout.
const OTHER_PAGES = [
  {
    // The old URL on purpose: stored citations use it, and the redirect to the
    // sidebar page must keep both the passage query and the anchor.
    name: 'woordenlijst',
    url: `/nl/algoritmekader/woordenlijst?${q('Governance gaat over de inrichting van', 'bijbehorende verantwoordelijkheden.')}#governance-91`,
  },
  {
    name: 'faq',
    url: `/nl/footer/vragen?${q('In het Algoritmeregister staat informatie over', 'Het register bestaat sinds december 2022.')}#question1`,
  },
  {
    name: 'over',
    url: `/nl/footer/over?${q('De regering wil dat de overheid', 'de wet en de regels volgt.')}`,
  },
  {
    name: 'home',
    url: `/nl?${q('Een algoritme is een set van', 'Meer over algoritmes.')}`,
  },
  {
    name: 'sjabloon',
    url: `/nl/sjablonen/octobox-anonimiseren?${q('Het algoritme in de software is', 'markeren en maskeren in een document.')}`,
  },
]

test.describe('bronpassage WCAG 2.1 A/AA — automated axe scan', () => {
  test('found: passage marked, banner shown', async ({ page }, testInfo) => {
    await open(page, FOUND)
    const { violations, summary } = await scanState(page, testInfo, 'found')
    expect(violations, `axe violations (found):\n${summary}`).toEqual([])
  })

  test('closed: marking dismissed', async ({ page }, testInfo) => {
    await open(page, FOUND)
    await page.getByRole('button', { name: 'Markering sluiten' }).click()
    await expect(page.locator('.source-passage')).toHaveCount(0)
    const { violations, summary } = await scanState(page, testInfo, 'closed')
    expect(violations, `axe violations (closed):\n${summary}`).toEqual([])
  })

  test('missing: passage no longer on the page', async ({ page }, testInfo) => {
    await open(page, MISSING)
    const { violations, summary } = await scanState(page, testInfo, 'missing')
    expect(violations, `axe violations (missing):\n${summary}`).toEqual([])
  })

  for (const { name, url } of OTHER_PAGES) {
    test(`found on ${name}`, async ({ page }, testInfo) => {
      await open(page, url)
      await expect(page.locator('.source-passage')).toContainText(
        'gemarkeerde passage'
      )
      const { violations, summary } = await scanState(page, testInfo, name)
      expect(violations, `axe violations (${name}):\n${summary}`).toEqual([])
    })
  }
})
