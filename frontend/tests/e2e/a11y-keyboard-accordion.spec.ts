// The accordion triggers are <div>/<span> with role="button" rather than a
// native <button> (SonarQube Web:S6819 flags this). A real <button> would give
// Enter/Space activation for free; with role="button" it has to be wired by
// hand, and that hand-wiring is exactly what silently rots. axe cannot catch a
// missing key handler -- it only sees the markup -- so this test drives the
// keyboard for real: WCAG 2.1.1 (Keyboard) and 4.1.2 (Name, Role, Value).
import { test, expect, type Page } from '@playwright/test'

// Matches both a native <button> (implicit role) and a <div role="button">, so
// this stays valid whichever way the markup goes.
const TRIGGER = '.supplier-header'

async function firstTrigger(page: Page) {
  const trigger = page.locator(TRIGGER).first()
  await trigger.waitFor({ state: 'visible', timeout: 20_000 })
  return trigger
}

test.describe.configure({ timeout: 120_000 })

test('sjablonen accordion is reachable and operable by keyboard alone', async ({
  page,
}) => {
  await page.goto('/nl/sjablonen', { waitUntil: 'networkidle' })
  const trigger = await firstTrigger(page)

  // Reachable: it must be able to take focus without a mouse.
  await trigger.focus()
  await expect(trigger).toBeFocused()

  const before = await trigger.getAttribute('aria-expanded')

  // Enter activates, as it would on a native button.
  await page.keyboard.press('Enter')
  await expect(trigger).not.toHaveAttribute('aria-expanded', before!)

  // Space activates too, and must not scroll the page instead.
  const afterEnter = await trigger.getAttribute('aria-expanded')
  await page.keyboard.press(' ')
  await expect(trigger).not.toHaveAttribute('aria-expanded', afterEnter!)
})

test('sjablonen accordion trigger exposes a button role and expanded state', async ({
  page,
}) => {
  await page.goto('/nl/sjablonen', { waitUntil: 'networkidle' })
  const trigger = await firstTrigger(page)

  // What a screen reader announces: role + state. Either a native <button> or
  // role="button" satisfies this, so the test stays valid if the markup is
  // later converted to a real button.
  await expect(trigger).toHaveAttribute('aria-expanded', /^(true|false)$/)
  const byRole = page.getByRole('button', { expanded: false }).first()
  await expect(byRole).toBeVisible()
})

async function expectKeyboardToggle(page: Page, selector: string) {
  const trigger = page.locator(selector).first()
  await trigger.waitFor({ state: 'visible', timeout: 25_000 })
  await expect(trigger).toHaveRole('button')
  await trigger.focus()
  await expect(trigger).toBeFocused()
  const before = await trigger.getAttribute('aria-expanded')
  expect(before).toMatch(/^(true|false)$/)
  await page.keyboard.press('Enter')
  await expect(page.locator(selector).first()).not.toHaveAttribute(
    'aria-expanded',
    before!
  )
  await page.locator(selector).first().focus()
  await page.keyboard.press(' ')
  await expect(page.locator(selector).first()).toHaveAttribute(
    'aria-expanded',
    before!
  )
}

async function openFirstAlgoritme(page: Page) {
  await page.goto('/nl/algoritme', { waitUntil: 'networkidle' })
  const link = page.locator('a[href*="/nl/algoritme/"]').first()
  await link.waitFor({ state: 'visible', timeout: 25_000 })
  await link.click()
  await page.waitForLoadState('networkidle')
}

test('faq question toggles by keyboard', async ({ page }) => {
  await page.goto('/nl/footer/vragen', { waitUntil: 'networkidle' })
  await expectKeyboardToggle(page, '.question-header')
})

test('algoritme detail help trigger toggles by keyboard', async ({ page }) => {
  await openFirstAlgoritme(page)
  await expectKeyboardToggle(page, '.question-mark:visible')
})

test('algoritme detail help trigger toggles by keyboard (mobile)', async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 900 })
  await openFirstAlgoritme(page)
  await page.locator('.accordion__item__header-trigger').first().click()
  await expectKeyboardToggle(
    page,
    '.accordion__item__content .question-mark:visible'
  )
})

test('dashboard tab toggles by keyboard', async ({ page }) => {
  await page.goto('/nl/dashboard', { waitUntil: 'networkidle' })
  await expectKeyboardToggle(page, '.tab .toggle')
})
