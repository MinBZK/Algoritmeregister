import { test, expect, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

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

async function go(page: Page, path: string) {
  await page.goto(path, { waitUntil: 'networkidle' })
  await expect(page.locator('#content')).toBeVisible({ timeout: 20_000 })
}

test.describe.configure({ timeout: 120_000 })

test('home /nl', async ({ page }) => {
  await go(page, '/nl')
  await scan(page, 'home')
})

test('algoritme listing', async ({ page }) => {
  await go(page, '/nl/algoritme')
  await scan(page, 'algoritme-listing')
})

test('algoritme listing — filter modal open (mobile)', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 })
  await go(page, '/nl/algoritme')
  const btn = page.locator('button', { hasText: /filter/i }).first()
  if (await btn.count()) {
    await btn.click().catch(() => {})
    await page.waitForTimeout(600)
  }
  await scan(page, 'algoritme-filter-modal')
})

test('algoritme detail', async ({ page }) => {
  await go(page, '/nl/algoritme')
  const link = page
    .locator('a.result--title, a[href*="/nl/algoritme/"]')
    .first()
  await link.waitFor({ state: 'visible', timeout: 15_000 })
  await link.click()
  await page.waitForLoadState('networkidle')
  await expect(page).toHaveURL(/\/nl\/algoritme\/.+/)
  await scan(page, 'algoritme-detail')
})

test('organisatie listing', async ({ page }) => {
  await go(page, '/nl/organisatie')
  await scan(page, 'organisatie-listing')
})

test('organisatie detail', async ({ page }) => {
  await go(page, '/nl/organisatie')
  const link = page.locator('a[href*="/nl/organisatie/"]').first()
  await link.waitFor({ state: 'visible', timeout: 15_000 })
  await link.click()
  await page.waitForLoadState('networkidle')
  await scan(page, 'organisatie-detail')
})

test('sjablonen', async ({ page }) => {
  await go(page, '/nl/sjablonen')
  await scan(page, 'sjablonen')
})

for (const p of ['toegankelijkheid', 'over-algoritmes', 'contact', 'vragen']) {
  test(`footer/${p}`, async ({ page }) => {
    await go(page, `/nl/footer/${p}`)
    await scan(page, `footer-${p}`)
  })
}
