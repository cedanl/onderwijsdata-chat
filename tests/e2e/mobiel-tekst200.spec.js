// #1296: op 390 px met de tekst op 200% scrolde /chat horizontaal (scrollWidth 486): het woordmerk in de navigatiebalk
// duwde de knoppen rechts 96 px buiten beeld, en het invoerveld en de verstuurknop groeiden niet mee met de tekst.
// Gemeten in de gebouwde app; de gewone weergaven (telefoon, tablet, liggend, desktop) mogen niet horizontaal scrollen.
// Draait zonder LLM: de chat-socket is nagebootst. Niet in CI. Draaien: `npx playwright test mobiel-tekst200`
// (playwright.config.js).
import { test, expect } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

async function openChat(page, tekstgrootte = null) {
  await page.routeWebSocket(/\/api\/chat/, () => {})
  await page.goto('/chat')
  await handleLoginIfNeeded(page)
  await page.locator('textarea.chat-input').waitFor()
  // Zoals een gebruiker de tekst groter zet: de rootgrootte, waar alle rem-maten op rusten.
  if (tekstgrootte) await page.evaluate(g => { document.documentElement.style.fontSize = g }, tekstgrootte)
}

const breedtes = page => page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, venster: window.innerWidth }))

test.describe('390 px met de tekst op 200% (#1296)', () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test('scrolt niet horizontaal; balk, invoerveld en verstuurknop blijven in beeld en bruikbaar', async ({ page }) => {
    await openChat(page, '200%')

    const { scroll, venster } = await breedtes(page)
    expect(scroll).toBe(venster)
    for (const knop of await page.locator('nav.navbar button:visible').all()) {
      const vak = await knop.boundingBox()
      expect(vak.x).toBeGreaterThanOrEqual(0)
      expect(vak.x + vak.width).toBeLessThanOrEqual(venster)
    }

    const veld = page.locator('textarea.chat-input')
    const verstuur = page.getByRole('button', { name: 'Verstuur bericht' })
    // Het invoerveld groeit mee met de tekst (minstens 16 px, dus nu het dubbele) en de verstuurknop ook.
    expect(parseFloat(await veld.evaluate(el => getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(30)
    const knop = await verstuur.boundingBox()
    expect(knop.width).toBeGreaterThanOrEqual(80)
    expect(knop.x + knop.width).toBeLessThanOrEqual(venster)
    await veld.fill('Hoeveel mbo-studenten waren er?')
    await expect(veld).toHaveValue('Hoeveel mbo-studenten waren er?')
    await expect(verstuur).toBeInViewport()
  })
})

for (const [naam, viewport] of [
  ['telefoon', { width: 390, height: 844 }],
  ['tablet', { width: 768, height: 1024 }],
  ['liggend', { width: 844, height: 390 }],
  ['desktop', { width: 1280, height: 800 }],
]) {
  test.describe(`gewone tekst, ${naam} (#1296)`, () => {
    test.use({ viewport })

    test('scrolt niet horizontaal', async ({ page }) => {
      await openChat(page)
      const { scroll, venster } = await breedtes(page)
      expect(scroll).toBe(venster)
    })
  })
}
