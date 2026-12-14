/**
 * Playwright-config voor het HTML-rapport in de browser (tests/e2e/rapport-toegankelijkheid.spec.js, de maat van
 * rapport- en chatgrafieken in rapport-grafiekmaat.spec.js en de printmeting van de rapportvorm Kort in
 * rapport-kort-print.spec.js, #997, en het volgen van een OS-wissel in modus Systeem in
 * rapport-thema-wissel.spec.js, #1685): geen app en geen webServer. De specs bouwen het rapport
 * zelf uit frontend/src/reportHtml.js en openen het in Chromium.
 * Eerst `cd frontend && npm install` en `npm install` in de root. Draaien:
 * npx playwright test --config=playwright.rapport.config.js
 * Draait niet in CI; de PDF-controle gebruikt pikepdf via `uv run`.
 */
import { defineConfig } from 'playwright/test'

export default defineConfig({
  testDir: './tests/e2e',
  testMatch: ['rapport-toegankelijkheid.spec.js', 'rapport-grafiekmaat.spec.js', 'rapport-kort-print.spec.js', 'rapport-thema-wissel.spec.js'],
  timeout: 120_000,
  retries: 0,
  workers: 1,
  use: { headless: true },
})
