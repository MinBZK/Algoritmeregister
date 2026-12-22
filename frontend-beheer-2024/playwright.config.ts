import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './tests/e2e',
  timeout: 30_000,
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  use: {
    // vite.config.ts sets server.port: 8080; override via E2E_BASE_URL in CI
    baseURL: process.env.E2E_BASE_URL || 'http://localhost:8080',
    trace: 'on-first-retry',
  },
  // Skip spawning a local dev server when targeting a deployed env. Set
  // E2E_BASE_URL to test against test/acc/prd from your machine.
  webServer:
    process.env.CI || process.env.E2E_BASE_URL
      ? undefined
      : {
          command: 'npm run dev',
          port: 8080,
          reuseExistingServer: true,
        },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
})
