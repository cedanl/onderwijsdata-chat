/**
 * Playwright-config voor de toegankelijkheid van het HTML-rapport (tests/e2e/rapport-toegankelijkheid.spec.js):
 * geen app en geen webServer. De spec bouwt het rapport zelf uit frontend/src/reportHtml.js en opent het in Chromium.
 * Eerst `cd frontend && npm install` en `npm install` in de root. Draaien:
 * npx playwright test --config=playwright.rapport.config.js
 * Draait niet in CI; de PDF-controle gebruikt pikepdf via `uv run`.
 */
import { defineConfig } from 'playwright/test'

export default defineConfig({
  testDir: './tests/e2e',
  testMatch: 'rapport-toegankelijkheid.spec.js',
  timeout: 120_000,
  retries: 0,
  workers: 1,
  use: { headless: true },
})
