import { defineConfig } from 'playwright/test'

// Tegen een app die al draait, op een eigen poort (E2E_BASE_URL=http://127.0.0.1:<poort>): geen `make dev`.
const BASE_URL = process.env.E2E_BASE_URL

export default defineConfig({
  testDir: './tests/e2e',
  // Het nepmodel heeft een eigen server en config (playwright.mock.config.js, #1065).
  // Het rapport-in-de-browser heeft geen app nodig: playwright.rapport.config.js.
  testIgnore: ['mock-llm.spec.js', 'rapport-toegankelijkheid.spec.js', 'rapport-grafiekmaat.spec.js'],
  timeout: 60_000,
  retries: 0,
  workers: 1,
  use: {
    baseURL: BASE_URL || 'http://localhost:5173',
    headless: true,
    screenshot: 'only-on-failure',
  },
  webServer: BASE_URL ? undefined : {
    command: 'make dev',
    url: 'http://localhost:5173',
    timeout: 30_000,
    reuseExistingServer: true,
  },
})
