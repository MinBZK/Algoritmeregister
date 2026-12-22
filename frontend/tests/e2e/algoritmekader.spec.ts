import { test, expect } from '@playwright/test'

// Brok 3.2: sidebar tree + breadcrumb for the Algoritmekader section.
// Requires the AK importer to have run against the local DB (249 pages).
//
// No `waitForLoadState('networkidle')` here on purpose: Nuxt's dev-mode HMR
// websocket keeps the network non-idle indefinitely, so that wait never
// resolves against `npm run dev`. Locator assertions below already
// auto-wait for hydration.

test('sidebar shows all 6 rubrieken and expands the current one', async ({
  page,
}) => {
  await page.goto('/nl/algoritmekader/onderwerpen/data')

  const sidebar = page.locator(
    'nav.ak-sidebar[aria-label="Algoritmekader navigatie"]'
  )
  await expect(sidebar).toBeVisible()

  const topLevelLinks = sidebar.locator('> ul.ak-sidebar-tree > li > div > a')
  await expect(topLevelLinks).toHaveCount(6)

  // "Onderwerpen" is an ancestor of the current page -- its toggle should
  // start expanded.
  const onderwerpenToggle = sidebar
    .locator('li', { hasText: 'Onderwerpen' })
    .first()
    .locator('> div > button')
  await expect(onderwerpenToggle).toHaveAttribute('aria-expanded', 'true')

  // Current page marked, not by color alone.
  const activeLink = sidebar.locator('a[aria-current="page"]')
  await expect(activeLink).toBeVisible()
  await expect(activeLink).toHaveText('Verantwoord datagebruik')
})

test('sidebar section expands after a CLIENT-SIDE navigation into it, not just on a hard load', async ({
  page,
}) => {
  // Regression: AkSidebarTree.vue lives inside the shared algoritmekader.vue
  // layout, which Nuxt does not remount when navigating client-side between
  // two AK pages -- its local `openState` ref, seeded once at mount from
  // buildAkTree()'s isOpen defaults, used to never update on a later
  // navigation, leaving the sidebar showing whatever was open on the page
  // where the component instance first mounted. Confirmed with precise
  // timing checks in a real (non-headless) browser: aria-expanded stayed
  // "false" indefinitely after the click, not a transient hydration delay.
  // Fixed with a `watch(() => props.activePath, ...)` that re-seeds it.
  await page.goto('/nl/algoritmekader')

  const link = page.getByRole('link', {
    name: 'Tijdlijn: alle deadlines op een rij',
  })
  await link.click()
  await expect(page).toHaveURL(
    /\/nl\/algoritmekader\/ai-verordening\/tijdlijn-ai-verordening$/
  )

  const sidebar = page.locator(
    'nav.ak-sidebar[aria-label="Algoritmekader navigatie"]'
  )
  const toggle = sidebar
    .locator('li', { hasText: 'AI-verordening' })
    .first()
    .locator('> div > button')
  await expect(toggle).toHaveAttribute('aria-expanded', 'true')

  const activeLink = sidebar.locator('a[aria-current="page"]')
  await expect(activeLink).toHaveText('Tijdlijn AI-verordening')
})

test('sidebar toggle is keyboard-operable', async ({ page }) => {
  await page.goto('/nl/algoritmekader')

  const sidebar = page.locator(
    'nav.ak-sidebar[aria-label="Algoritmekader navigatie"]'
  )
  const toggle = sidebar
    .locator('li', { hasText: 'Onderwerpen' })
    .first()
    .locator('> div > button')

  await expect(toggle).toHaveAttribute('aria-expanded', 'false')

  // Retries the action itself (not just the assertion): the SSR markup is
  // already correct so the check above can pass before Vue's client-side
  // listener has attached, and a keypress that lands in that window is
  // lost. toPass() re-fires focus+Enter until one lands post-hydration.
  await expect(async () => {
    await toggle.focus()
    await page.keyboard.press('Enter')
    await expect(toggle).toHaveAttribute('aria-expanded', 'true')
  }).toPass({ timeout: 10_000 })
})

test('breadcrumb shows the full ancestor chain with working links', async ({
  page,
}) => {
  // Verified against the real DB (`hide_path = false`) -- all /onderwerpen/*
  // pages turned out to have hide_path=true (hide: [path] in their real
  // frontmatter), so that section can't be used here.
  await page.goto('/nl/algoritmekader/levenscyclus/probleemanalyse')

  const crumbs = page.locator('.breadcrumb ol li')
  await expect(crumbs).toContainText([
    'Home',
    'Algoritmekader',
    'Levenscyclus algoritmes en AI',
    'Fase 1, probleemanalyse',
  ])

  await page.locator('.breadcrumb a', { hasText: 'Levenscyclus' }).click()
  await expect(page).toHaveURL(/\/nl\/algoritmekader\/levenscyclus$/)
})

test('breadcrumb shows even on a hide_path page (deliberate override)', async ({
  page,
}) => {
  // onderwerpen/data.md has `hide: [path]` in its real frontmatter and the
  // source AK site hides its breadcrumb there -- but we deliberately show
  // it anyway, since our register always has the full ancestor chain.
  await page.goto('/nl/algoritmekader/onderwerpen/data')

  const crumbs = page.locator('.breadcrumb ol li')
  await expect(crumbs).toContainText([
    'Home',
    'Algoritmekader',
    'Onderwerpen',
    'Verantwoord datagebruik',
  ])
})

test('non-AK breadcrumb is unaffected', async ({ page }) => {
  await page.goto('/nl/algoritme')

  const crumbs = page.locator('.breadcrumb ol li')
  await expect(crumbs).toContainText(['Home', 'Algoritmes'])
})
