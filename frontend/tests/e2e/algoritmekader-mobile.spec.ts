import { test, expect, type Locator, type Page } from '@playwright/test'

// Brok 3.3: mobile drill-down nav (AkMobileNav.vue) + desktop-sidebar
// regression guard. No `waitForLoadState('networkidle')` -- see the note in
// algoritmekader.spec.ts, same reasoning applies here.

const MOBILE_VIEWPORT = { width: 375, height: 800 }

// Retries the click itself, not just the assertion: the SSR markup is
// already correct (so a plain visibility check on the trigger passes before
// hydration), but a click that lands before Vue's listener attaches is
// lost -- same hydration race as the desktop keyboard-toggle test in
// algoritmekader.spec.ts. Re-clicking until the panel actually opens avoids
// that window.
async function openPanel(page: Page): Promise<Locator> {
  const trigger = page.locator('.ak-mobile-nav__trigger')
  const panel = page.locator('#ak-mobile-nav-panel')
  await expect(async () => {
    await trigger.click()
    await expect(panel).toBeVisible()
  }).toPass({ timeout: 10_000 })
  return panel
}

test.describe('Algoritmekader mobile drill-down nav', () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize(MOBILE_VIEWPORT)
  })

  test('trigger visible, desktop sidebar hidden', async ({ page }) => {
    await page.goto('/nl/algoritmekader/onderwerpen/data')
    await expect(page.locator('.ak-mobile-nav__trigger')).toBeVisible()
    await expect(page.locator('nav.ak-sidebar')).toBeHidden()
  })

  test('open lands on the current rubriek, back returns to the top list', async ({
    page,
  }) => {
    await page.goto('/nl/algoritmekader/onderwerpen/data')
    const panel = await openPanel(page)

    await expect(panel.locator('.ak-mobile-nav__title')).toHaveText(
      'Onderwerpen'
    )

    const activeLink = panel.locator('a[aria-current="page"]')
    await expect(activeLink).toHaveText('Verantwoord datagebruik')

    await panel.locator('.ak-mobile-nav__back').click()
    await expect(panel.locator('.ak-mobile-nav__title')).toHaveText(
      'Algoritmekader'
    )
    // Same 6 rubrieken as the desktop tree (algoritmekader.spec.ts).
    await expect(panel.locator('.ak-mobile-nav__row')).toHaveCount(6)
  })

  test('drilling into a rubriek shows its children', async ({ page }) => {
    await page.goto('/nl/algoritmekader')
    const panel = await openPanel(page)

    await panel.getByRole('button', { name: 'Open Rollen' }).click()

    await expect(panel.locator('.ak-mobile-nav__title')).toHaveText('Rollen')
    await expect(panel.locator('a', { hasText: 'Jurist' })).toBeVisible()
  })

  test('Escape closes the panel and returns focus to the trigger', async ({
    page,
  }) => {
    await page.goto('/nl/algoritmekader')
    const trigger = page.locator('.ak-mobile-nav__trigger')
    await openPanel(page)

    await page.keyboard.press('Escape')
    await expect(page.locator('#ak-mobile-nav-panel')).toHaveCount(0)
    await expect(trigger).toBeFocused()
  })

  test('clicking a link closes the panel and navigates', async ({ page }) => {
    await page.goto('/nl/algoritmekader')
    const panel = await openPanel(page)

    await panel.locator('a', { hasText: 'Soorten algoritmes en AI' }).click()

    await expect(page).toHaveURL(/soorten-algoritmes-en-ai/)
    await expect(page.locator('#ak-mobile-nav-panel')).toHaveCount(0)
  })

  test('focus stays within the open panel while tabbing', async ({ page }) => {
    // Guards ModalShell's focus-trap: it scopes the "disable everything
    // else" pass by containment within .modal-view, not by a hardcoded
    // class-name list -- a real bug found while building this panel (the
    // old scoping would have made this panel's own links/buttons
    // untabbable too).
    await page.goto('/nl/algoritmekader/onderwerpen/data')
    await openPanel(page)

    for (let i = 0; i < 20; i++) {
      await page.keyboard.press('Tab')
      const focusStayedInPanel = await page.evaluate(() => {
        const panel = document.getElementById('ak-mobile-nav-panel')
        return !!panel && panel.contains(document.activeElement)
      })
      expect(focusStayedInPanel).toBe(true)
    }
  })
})

test.describe('Algoritmekader desktop sidebar (regression)', () => {
  test('mobile trigger hidden, desktop sidebar visible', async ({ page }) => {
    await page.goto('/nl/algoritmekader/onderwerpen/data')
    await expect(page.locator('.ak-mobile-nav__trigger')).toBeHidden()
    await expect(page.locator('nav.ak-sidebar')).toBeVisible()
  })
})
