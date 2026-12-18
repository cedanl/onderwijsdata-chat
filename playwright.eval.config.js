/**
 * Playwright-config voor de evals tegen een draaiende omgeving (#169): geen webServer, geen browser.
 * Lokaal: npx playwright test real-questions --config=playwright.eval.config.js
 * met EVAL_BASE_URL, EVAL_USERNAME en EVAL_PASSWORD in de omgeving (zie tests/ijkwaarden/README.md).
 *
 * Grenzen van een run (#1725), van binnen naar buiten: een vraag 300 s (gesprek.js), een test 300 s per run, de hele run
 * `globalTimeout` (2 h 20 min), de waakhond in de CI-job (`timeout`, standaard 9000 s = 2 h 30 min) en de job zelf (3 h).
 * Elke grens ligt onder de volgende, zodat een hang uitkomt bij de binnenste die nog werkt en de job faalt met zijn
 * artifacts in plaats van geannuleerd te worden.
 */
import { defineConfig } from 'playwright/test'

export default defineConfig({
  testDir: './tests/e2e',
  timeout: 60_000,
  retries: 0,
  workers: 1,
  // Onder de waakhond van eval:bronwaarheid (EVAL_WATCHDOG_S, 9000 s): stopt de runner zelf, dan draait de teardown nog.
  globalTimeout: 8_400_000,
  reporter: [['list'], ['json', { outputFile: 'eval_results/playwright-eval.json' }]],
  // De verslagen komen uit de runs van alle workers samen: Playwright start na een mislukte test een nieuwe (#753).
  globalSetup: './tests/e2e/eval-setup.js',
  globalTeardown: './tests/e2e/eval-teardown.js',
})
