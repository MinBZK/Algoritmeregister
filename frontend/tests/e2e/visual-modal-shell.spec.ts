import { test, expect, type Page } from '@playwright/test'

test.describe.configure({ timeout: 180_000 })

const MOBILE_VIEWPORT = { width: 375, height: 800 }

async function openUntilVisible(page: Page, trigger: string, panel: string) {
  await expect(async () => {
    await page.locator(trigger).first().click()
    await expect(page.locator(panel)).toBeVisible()
  }).toPass({ timeout: 20_000 })
  await page.waitForTimeout(500)
}

test('algoritme listing — filter modal (mobile)', async ({ page }) => {
  await page.setViewportSize(MOBILE_VIEWPORT)
  await page.goto('/nl/algoritme', { waitUntil: 'networkidle' })
  await openUntilVisible(
    page,
    'button:has-text("Filter")',
    '[aria-labelledby="mobileFilterTitle"]'
  )
  await expect(page).toHaveScreenshot('filter-modal-mobile.png', {
    maxDiffPixelRatio: 0.01,
    animations: 'disabled',
  })
})

test('algoritmekader — mobile navigation modal', async ({ page }) => {
  await page.setViewportSize(MOBILE_VIEWPORT)
  await page.goto('/nl/algoritmekader/onderwerpen/data', {
    waitUntil: 'networkidle',
  })
  await openUntilVisible(
    page,
    '.ak-mobile-nav__trigger',
    '#ak-mobile-nav-panel'
  )
  await expect(page).toHaveScreenshot('ak-mobile-nav-modal.png', {
    maxDiffPixelRatio: 0.01,
    animations: 'disabled',
  })
})
