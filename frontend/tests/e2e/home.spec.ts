import { test, expect } from '@playwright/test'

// All tests pin to /nl so the locale (and thus title + UI text) is
// deterministic regardless of the browser's Accept-Language header.

test('home page loads', async ({ page }) => {
  await page.goto('/nl')
  // Smoke check: app booted and Nuxt set a title. Asserting *content* of
  // the title would couple this test to CMS content state — when the CMS
  // hasn't seeded the key, p() returns the raw key (e.g. "Home.title-tag")
  // which is a backend-data condition, not a frontend regression.
  await expect(page).not.toHaveTitle('')
})

test('home page renders the main content container', async ({ page }) => {
  await page.goto('/nl')
  // The default layout wraps the route slot in #content (see app/layouts/default.vue)
  await expect(page.locator('#content')).toBeVisible()
})

// --------------------------------------------------------------------------
// Quick-win flows from the e2e plan.
// --------------------------------------------------------------------------

test('algorithm listing → click first card → detail page renders the same name', async ({
  page,
}) => {
  await page.goto('/nl/algoritme')
  await page.waitForLoadState('networkidle')

  // Skip gracefully when the DB is empty (no-results screen is rendered).
  if (
    await page
      .locator('.no-results')
      .isVisible()
      .catch(() => false)
  ) {
    test.skip(
      true,
      'No algorithms in the local DB — seed data to run this test'
    )
  }

  const firstResult = page.locator('a.result--title').first()
  await firstResult.waitFor({ state: 'visible', timeout: 15_000 })
  const expectedName = (await firstResult.locator('h2').innerText()).trim()
  expect(expectedName.length).toBeGreaterThan(0)

  await firstResult.click()
  // Detail URL is /nl/algoritme/<one-or-more-segments> — real URLs nest
  // org code + numeric ids + slug, e.g. /nl/algoritme/oorg10002/.../slug.
  await expect(page).toHaveURL(/\/nl\/algoritme\/.+/)
  await expect(page.getByRole('heading', { name: expectedName })).toBeVisible({
    timeout: 10_000,
  })
})

test('search bar on home submits to the listing with the query in the URL', async ({
  page,
}) => {
  await page.goto('/nl')
  await page.waitForLoadState('networkidle')

  const searchInput = page.locator('input[aria-autocomplete="list"]').first()
  await searchInput.waitFor({ state: 'visible' })
  await searchInput.fill('test')

  // doSearch awaits getFullNameOrganisation against the backend before
  // navigating. Wait for that request so the assertion isn't racing the
  // network. Generous timeout because the live env's first call can be
  // cold-cache slow.
  const orgRequest = page.waitForResponse(
    (resp) => /\/api\/organisation\/NLD\/test/.test(resp.url()),
    { timeout: 15_000 }
  )
  await searchInput.press('Enter')
  await orgRequest

  await expect(page).toHaveURL(/\/nl\/algoritme(\?|$)/, { timeout: 15_000 })
})

test('footer link uses SPA navigation, not a hard reload', async ({ page }) => {
  await page.goto('/nl')
  await page.waitForLoadState('networkidle')

  // Tag the page so we can detect a hard reload (which wipes globals).
  await page.evaluate(() => {
    ;(window as unknown as { __spaMarker: boolean }).__spaMarker = true
  })

  // Footer renders multiple "over-algoritmes" anchors (one per layout slot).
  // Scope to the footer landmark to pick the one users actually click.
  const footerLink = page
    .locator('.footer a[href$="/footer/over-algoritmes"]')
    .first()
  await footerLink.click()
  await expect(page).toHaveURL(/\/nl\/footer\/over-algoritmes$/, {
    timeout: 10_000,
  })

  const survived = await page.evaluate(
    () => (window as unknown as { __spaMarker?: boolean }).__spaMarker === true
  )
  expect(survived).toBe(true)
})

for (const oldLocale of ['en', 'fy']) {
  test(`/${oldLocale} redirects to the Dutch homepage`, async ({ page }) => {
    await page.goto(`/${oldLocale}`)
    await expect(page).toHaveURL(/\/nl$/, { timeout: 10_000 })
  })

  test(`/${oldLocale} sub-pages redirect to their Dutch counterpart`, async ({
    page,
  }) => {
    await page.goto(`/${oldLocale}/footer/over-algoritmes`)
    await expect(page).toHaveURL(/\/nl\/footer\/over-algoritmes$/, {
      timeout: 10_000,
    })
  })
}

test('the language picker is gone from the header', async ({ page }) => {
  await page.goto('/nl')
  await page.waitForLoadState('networkidle')

  await expect(page.locator('.language-button')).toHaveCount(0)
})

test('the assistant widget is present on the home page and the register', async ({
  page,
}) => {
  for (const path of ['/nl', '/nl/algoritme', '/nl/algoritmekader']) {
    await page.goto(path)
    await expect(page.locator('#webchat')).toHaveCount(1)
    await expect(page.locator('h1').first()).toBeVisible()
  }
})

test('a skip link leads straight to the assistant', async ({ page }) => {
  for (const path of ['/nl', '/nl/algoritmekader']) {
    await page.goto(path)

    const skip = page.locator('.skiplinks a[href="#chat-widget-trigger"]')
    await expect(skip).toHaveCount(1)
    await expect(skip).not.toBeInViewport()

    await skip.focus()
    await expect(skip).toBeInViewport()

    await expect(page.locator('#chat-widget-trigger')).toHaveCount(1)

    // Moet de widget openen met de focus op het paneel, niet alleen naar de
    // bubbel springen. Herhaalt de toets zelf (hydration race): een Enter vóór
    // de listener springt alleen naar het anker en laat de widget dicht.
    await expect(async () => {
      await skip.focus()
      await skip.press('Enter')
      await expect(page.locator('#chat-widget-trigger')).toHaveAttribute(
        'aria-expanded',
        'true',
        { timeout: 1_000 }
      )
    }).toPass({ timeout: 10_000 })
    await expect(page.locator('.widget-panel')).toBeFocused()
    await page.keyboard.press('Escape')
  }
})

test('the skip link disappears when the assistant fails to load', async ({
  page,
}) => {
  // Zonder bundel is er geen doel, dus hoort de link uit de tabvolgorde.
  await page.route('**/ida/widget.js', (route) => route.abort())
  await page.goto('/nl')
  await expect(page.locator('#content')).toBeVisible({ timeout: 20_000 })
  await expect(page.locator('#chat-widget-trigger')).toHaveCount(0)

  const skip = page.locator('.skiplinks a[href="#chat-widget-trigger"]')
  await expect(skip).toHaveCount(1)
  await expect(skip).toBeHidden()
})
