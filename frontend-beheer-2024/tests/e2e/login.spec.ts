import { test, expect } from '@playwright/test'

// In CI, baseURL points at the test ingress root; the admin SPA lives under
// /selfserviceformulier. Locally Playwright spawns `npm run dev` which serves
// the SPA at root, so handle both — navigate to the absolute path only when
// it isn't already part of baseURL.
// Trailing slash is required — without it the ingress / nginx serves 404.
const ADMIN_PATH = '/selfserviceformulier/'

test('login flow lands on Keycloak or the SPA shell', async ({
  page,
  baseURL,
}) => {
  const target =
    baseURL && baseURL.includes(ADMIN_PATH) ? '/' : ADMIN_PATH

  // Don't wait for `load` — Keycloak's interstitial often hides the body
  // and triggers further redirects; `domcontentloaded` is enough to assert
  // we navigated somewhere real.
  const response = await page.goto(target, { waitUntil: 'domcontentloaded' })

  // The initial GET must succeed (any 2xx/3xx; not a 5xx or DNS error).
  // After redirects we end up either on the SPA or on Keycloak's login.
  expect(response?.ok()).toBe(true)
  await expect(page).not.toHaveTitle('')

  // Final URL is either the admin SPA or the Keycloak realm endpoint.
  // We don't assert on body visibility because Keycloak's pre-redirect
  // pages can be display:none until JS runs.
  const url = page.url()
  expect(url).toMatch(/(selfserviceformulier|realms\/|auth\/)/)
})
