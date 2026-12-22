import { test, expect, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

// Brok 3.3: axe scan for the Algoritmekader section (desktop sidebar +
// mobile drill-down nav), same tags/pattern as a11y-sitewide.spec.ts.
// No `networkidle` -- see the note in algoritmekader.spec.ts.
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

const AK_PAGE = '/nl/algoritmekader/onderwerpen/data'

async function scan(page: Page, label: string) {
  const { violations } = await new AxeBuilder({ page }).withTags(TAGS).analyze()
  const summary = violations
    .map(
      (v) =>
        `  ${v.id} [${v.impact}] ×${v.nodes.length} — ${v.help}\n` +
        v.nodes
          .slice(0, 2)
          .map((n) => `      ${n.target.join(' ')}`)
          .join('\n')
    )
    .join('\n')
  expect(violations, `${label}:\n${summary}`).toEqual([])
}

test('desktop: AK page with sidebar + breadcrumb', async ({ page }) => {
  await page.goto(AK_PAGE)
  await expect(page.locator('nav.ak-sidebar')).toBeVisible()
  await scan(page, 'algoritmekader-desktop')
})

test('mobile: AK page with drill-down panel closed', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 })
  await page.goto(AK_PAGE)
  await expect(page.locator('.ak-mobile-nav__trigger')).toBeVisible()
  await scan(page, 'algoritmekader-mobile-closed')
})

test('mobile: AK page with drill-down panel open', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 })
  await page.goto(AK_PAGE)

  const trigger = page.locator('.ak-mobile-nav__trigger')
  const panel = page.locator('#ak-mobile-nav-panel')
  // Retries the click itself (hydration race) -- same pattern as
  // algoritmekader-mobile.spec.ts.
  await expect(async () => {
    await trigger.click()
    await expect(panel).toBeVisible()
  }).toPass({ timeout: 10_000 })

  await scan(page, 'algoritmekader-mobile-open')
})

const PAGE_TYPES: { label: string; path: string }[] = [
  { label: 'homepage', path: '/nl/algoritmekader' },
  {
    label: 'grid-card index page (AkChildCards)',
    path: '/nl/algoritmekader/soorten-algoritmes-en-ai',
  },
  {
    label: 'admonitions + <details> expanders page',
    path: '/nl/algoritmekader/onderwerpen/bias-en-non-discriminatie',
  },
  {
    label: 'raw-markdown data table page',
    path: '/nl/algoritmekader/onderwerpen/transparantie',
  },
  {
    label: 'taxonomy-scoped requirement table page (AkRelatedPagesTable)',
    path: '/nl/algoritmekader/voldoen-aan-wetten-en-regels/vereisten',
  },
  {
    label: 'vereiste page with normal + AI-Act badges (AkPageTags)',
    path: '/nl/algoritmekader/voldoen-aan-wetten-en-regels/vereisten/aia-00-verboden-AI-praktijken',
  },
  {
    label: 'hulpmiddel page with reversed tables (AkRelatedPagesSimpleTable)',
    path: '/nl/algoritmekader/voldoen-aan-wetten-en-regels/hulpmiddelen/ALTAI',
  },
  {
    label: 'page with a working table of contents (AkToc)',
    path: '/nl/algoritmekader/over-het-algoritmekader',
  },
]

for (const { label, path } of PAGE_TYPES) {
  test(`page type: ${label}`, async ({ page }) => {
    await page.goto(path)
    await scan(page, `algoritmekader-page-type-${label}`)
  })
}

test('woordenlijst: the "?" opens the definition by keyboard, axe clean closed and open', async ({
  page,
}) => {
  await page.goto('/nl/algoritmekader/onderwerpen/bias-en-non-discriminatie')

  const toggle = page.locator('.ak-body .ak-term__toggle').first()
  await expect(toggle).toBeVisible()
  const definition = page.locator(
    `#${await toggle.getAttribute('aria-controls')}`
  )
  await expect(definition).toBeHidden()
  await scan(page, 'algoritmekader-woordenlijst-closed')

  await toggle.focus()
  await expect(toggle).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(toggle).toHaveAttribute('aria-expanded', 'true')
  await expect(definition).toBeVisible()
  await expect(definition).not.toBeEmpty()
  await scan(page, 'algoritmekader-woordenlijst-open')

  await page.keyboard.press('Space')
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await expect(definition).toBeHidden()

  const terms = await page
    .locator('.ak-body .ak-term__toggle')
    .evaluateAll((toggles) =>
      toggles.map((toggle) => toggle.previousSibling?.textContent)
    )
  expect(new Set(terms).size).toBe(terms.length)
})
