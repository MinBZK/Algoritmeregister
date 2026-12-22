// Pixel baseline for the sjablonen accordion header. Converting its trigger
// from <div role="button"> to a native <button> pulls in user-agent button
// styling (border, background, font, text-align), which is the one risk of that
// change that neither axe nor a keyboard test can see. Run before the change to
// record the baseline, and after it to prove the rendering is unchanged.
import { test, expect } from '@playwright/test'

test.describe.configure({ timeout: 120_000 })

test('sjablonen accordion header renders unchanged', async ({ page }) => {
  await page.goto('/nl/sjablonen', { waitUntil: 'networkidle' })

  // Matches both a native <button> and a <div role="button">.
  const header = page.locator('.supplier-header').first()
  await header.waitFor({ state: 'visible', timeout: 20_000 })
  await expect(header).toHaveScreenshot('sjablonen-accordion-header.png', {
    maxDiffPixelRatio: 0.01,
  })
})
