import { test, expect, type Page, type TestInfo } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import fs from 'node:fs'
import path from 'node:path'

// WCAG 2.1 level A + AA — the compliance target for Dutch government sites
// (Tijdelijk besluit digitale toegankelijkheid overheid / EN 301 549).
// axe-core only automates ~half of the issues by volume; the manual checks
// live in the internal design notes and must pass too before claiming conformance.
const WCAG_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

// Axe on the fully expanded dashboard (dozens of charts + SVG maps) is slow.
const A11Y_TIMEOUT = 180_000

// Runs axe against the current page state, writes the raw violations JSON to
// test-results/a11y/ (gitignored) so the WCAG_AUDIT.md tracking workflow can
// ingest it, and returns a compact human/agent-readable summary.
async function scanState(page: Page, testInfo: TestInfo, state: string) {
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze()

  const outDir = path.join(process.cwd(), 'test-results', 'a11y')
  fs.mkdirSync(outDir, { recursive: true })
  fs.writeFileSync(
    path.join(outDir, `dashboard-${state}.json`),
    JSON.stringify(results.violations, null, 2)
  )
  await testInfo.attach(`axe-dashboard-${state}`, {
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

async function gotoDashboard(page: Page) {
  // Pin to /nl so UI text (and axe's lang checks) are deterministic.
  await page.goto('/nl/dashboard')
  await page.waitForLoadState('networkidle')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible({
    timeout: 30_000,
  })
}

async function expandAllPanels(page: Page) {
  // dashboard.vue renders one expand/collapse-all toggle above the panels.
  await page.getByRole('button', { name: 'Alles uitklappen' }).click()
  // Charts load Highcharts + its accessibility module async — wait for the
  // first chart root and for the network to settle before scanning.
  await page
    .locator('.highcharts-root')
    .first()
    .waitFor({ state: 'visible', timeout: 30_000 })
  await page.waitForLoadState('networkidle')
}

test.describe('dashboard WCAG 2.1 A/AA — automated axe scan', () => {
  test.describe.configure({ timeout: A11Y_TIMEOUT })

  test('default state (panels collapsed) has no detectable violations', async ({
    page,
  }, testInfo) => {
    await gotoDashboard(page)
    const { violations, summary } = await scanState(page, testInfo, 'default')
    expect(violations, `axe violations (default state):\n${summary}`).toEqual(
      []
    )
  })

  test('all panels expanded (charts + maps) has no detectable violations', async ({
    page,
  }, testInfo) => {
    await gotoDashboard(page)
    await expandAllPanels(page)
    const { violations, summary } = await scanState(page, testInfo, 'expanded')
    expect(violations, `axe violations (expanded state):\n${summary}`).toEqual(
      []
    )
  })

  test('data-table view (the accessible chart fallback) has no detectable violations', async ({
    page,
  }, testInfo) => {
    await gotoDashboard(page)
    await expandAllPanels(page)
    // Every panel with a chart offers a table toggle (.button-table). Switch
    // them all so the scan covers the fallback tables users of assistive
    // technology are steered to.
    const toggles = page.locator('.button-table:visible')
    const count = await toggles.count()
    for (let i = 0; i < count; i++) {
      await toggles.nth(i).click()
    }
    await page.waitForLoadState('networkidle')
    const { violations, summary } = await scanState(page, testInfo, 'tables')
    expect(violations, `axe violations (table view):\n${summary}`).toEqual([])
  })
})
