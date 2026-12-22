// Pixel baselines for the remaining `role="button"` triggers before converting
// them to native <button> (SonarQube Web:S6819). A native button drags in
// user-agent styling -- border, background, font, line-height, text-align --
// and that is the one risk neither axe nor a keyboard test can see. Capture
// against the old markup, then re-run after the conversion.
import { test, expect, type Page, type Locator } from '@playwright/test'

test.describe.configure({ timeout: 180_000 })

async function shot(target: Locator, name: string) {
  await target.waitFor({ state: 'visible', timeout: 25_000 })
  await expect(target).toHaveScreenshot(name, { maxDiffPixelRatio: 0.01 })
}

async function openFirstAlgoritme(page: Page) {
  await page.goto('/nl/algoritme', { waitUntil: 'networkidle' })
  const link = page.locator('a[href*="/nl/algoritme/"]').first()
  await link.waitFor({ state: 'visible', timeout: 25_000 })
  await link.click()
  await page.waitForLoadState('networkidle')
}

test('faq accordion trigger', async ({ page }) => {
  await page.goto('/nl/footer/vragen', { waitUntil: 'networkidle' })
  await shot(
    page.locator('.question-header').first(),
    'faq-question-header.png'
  )
})

test('algoritme detail — help trigger (question mark)', async ({ page }) => {
  await openFirstAlgoritme(page)
  await shot(
    page.locator('.question-mark').first(),
    'algoritme-question-mark.png'
  )
})

test('algoritme detail — accordion trigger (mobile)', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 900 })
  await openFirstAlgoritme(page)
  await shot(
    page.locator('.accordion__item__header-trigger').first(),
    'algoritme-accordion-trigger.png'
  )
})

test('algoritme detail — help trigger in accordion (mobile)', async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 900 })
  await openFirstAlgoritme(page)
  await page.locator('.accordion__item__header-trigger').first().click()
  await shot(
    page.locator('.accordion__item__content .question-mark').first(),
    'algoritme-accordion-question-mark.png'
  )
})

test('algoritme detail — table header row with help trigger', async ({
  page,
}) => {
  await openFirstAlgoritme(page)
  await shot(
    page.locator('.table__data-overview th').first(),
    'algoritme-table-header-cell.png'
  )
})

test('faq accordion trigger — expanded', async ({ page }) => {
  await page.goto('/nl/footer/vragen', { waitUntil: 'networkidle' })
  await page.locator('.question-header').first().click()
  await shot(
    page.locator('.question-header').first(),
    'faq-question-header-expanded.png'
  )
})

test('dashboard tab trigger', async ({ page }) => {
  await page.goto('/nl/dashboard', { waitUntil: 'networkidle' })
  await shot(page.locator('.tab .toggle').first(), 'dashboard-tab-toggle.png')
})

test('dashboard tab trigger — expanded', async ({ page }) => {
  await page.goto('/nl/dashboard', { waitUntil: 'networkidle' })
  await page.locator('.tab .toggle').first().click()
  await page.waitForTimeout(1000)
  await shot(
    page.locator('.tab .toggle').first(),
    'dashboard-tab-toggle-expanded.png'
  )
})

// The tree toggle only renders in the organisation-hierarchy context
// (v-show="isOrgOverview || isAlgoritmeHierarchy"), i.e. the organisation
// overview rather than the algorithm listing.
test('filter tree — toggle children', async ({ page }) => {
  await page.goto('/nl/organisatie', { waitUntil: 'networkidle' })
  await shot(
    page.locator('.toggle-children:visible').first(),
    'filter-toggle-children.png'
  )
})
