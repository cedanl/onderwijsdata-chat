// AI Act art. 50 lid 1 (docs/compliance/ai-act-art-50.md): vóór de eerste vraag ziet de gebruiker dat hij met een
// AI-assistent praat, op een breed scherm en op een telefoon van 390 px. De regel onder het invoerveld staat op een smal
// scherm niet (`!narrowScreen`); de melding in de lege chat hangt daar niet van af.
//
// Draait zonder LLM: de chat-socket is nagebootst en antwoordt alleen op de heartbeat. Niet in CI. Draaien:
// `npx playwright test tests/e2e/ai-melding.spec.js` (playwright.config.js; met het pad, want een los woord past ook op
// de map van een worktree), of tegen een app op een eigen poort met
// E2E_BASE_URL=http://127.0.0.1:<poort>.
import { test, expect, devices } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const TELEFOON = (({ defaultBrowserType: _, ...apparaat }) => apparaat)(devices['iPhone 14'])

for (const [scherm, apparaat] of [
  ['desktop 1280 px', { viewport: { width: 1280, height: 800 } }],
  ['telefoon 390 px', TELEFOON],
]) {
  test.describe(`AI-melding vóór de eerste vraag, ${scherm}`, () => {
    test.use(apparaat)

    test('de lege chat zegt dat je met een AI-assistent praat', async ({ page }) => {
      await page.routeWebSocket(/\/api\/chat/, ws => ws.onMessage(tekst => {
        if (JSON.parse(tekst).action === 'ping') ws.send(JSON.stringify({ type: 'pong' }))
      }))
      await page.goto('/chat')
      await handleLoginIfNeeded(page)

      // Lege chat: het welkom staat er, nog geen bericht.
      await expect(page.locator('.chat-welcome')).toBeVisible()
      await expect(page.locator('.message')).toHaveCount(0)

      const melding = page.getByRole('note').filter({ hasText: 'Je praat met een AI-assistent' })
      await expect(melding).toBeVisible()
      await expect(melding).toBeInViewport()
      await expect(melding).toContainText('Een AI-model schrijft de antwoorden')
    })
  })
}
