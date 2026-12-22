import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './tests/e2e',
  testIgnore: process.env.CI ? ['**/visual-*.spec.ts'] : [],
  timeout: 30_000,
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://localhost:3000',
    trace: 'on-first-retry',
  },
  // Boot a local dev server only when we're testing localhost (no
  // E2E_BASE_URL set) and not running in CI. Letting devs do
  //   E2E_BASE_URL=https://test.algoritmeoverheid.nl npx playwright test
  // and have Playwright skip the dev server.
  webServer:
    process.env.CI || process.env.E2E_BASE_URL
      ? undefined
      : {
          command: 'npm run dev',
          port: 3000,
          reuseExistingServer: true,
        },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
})
