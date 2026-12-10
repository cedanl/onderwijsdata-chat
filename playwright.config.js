import { defineConfig } from 'playwright/test'

export default defineConfig({
  testDir: './tests/e2e',
  // Het nepmodel heeft een eigen server en config (playwright.mock.config.js, #1065).
  // Het rapport-in-de-browser heeft geen app nodig: playwright.rapport.config.js.
  testIgnore: ['mock-llm.spec.js', 'rapport-toegankelijkheid.spec.js', 'rapport-grafiekmaat.spec.js'],
  timeout: 60_000,
  retries: 0,
  workers: 1,
  use: {
    baseURL: 'http://localhost:5173',
    headless: true,
    screenshot: 'only-on-failure',
  },
  webServer: {
    command: 'make dev',
    url: 'http://localhost:5173',
    timeout: 30_000,
    reuseExistingServer: true,
  },
})
