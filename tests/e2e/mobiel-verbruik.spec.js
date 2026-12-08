// #1463: de verbruiksmeter van het tokenbudget op een telefoon (390x844, ook met de tekst op 200%) en op desktop.
// Op een telefoon geen extra regel in de invoervoet: de meter staat in het ⋯-menu onder "Verbruik", de waarschuwing
// vanaf 80% op de plek van de banners boven het invoerveld. Geen horizontale scroll, het invoerkader verspringt niet
// als de stand binnenkomt, en de tikvlakken zijn minstens 44 px. Draait zonder LLM en zonder login: de chat-socket en
// GET /api/usage zijn nagebootst. Niet in CI. Draaien: `npx playwright test mobiel-verbruik` (playwright.config.js).
import { test, expect } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const stand = (percentage, vragenOver) => ({
  periode: 'dag', percentage, vragen_over: vragenOver, reset: 'morgen', dag: percentage, maand: 12, melding: null,
})

// Opent /chat met een nagebootste socket; geeft een functie die de server een event laat sturen.
async function openChat(page, tekstgrootte = null) {
  let socket
  await page.routeWebSocket(/\/api\/chat/, ws => { socket = ws })
  await page.route('**/api/usage', route => route.fulfill({ status: 204 }))
  await page.goto('/chat')
  await handleLoginIfNeeded(page)
  await page.locator('textarea.chat-input').waitFor()
  await expect.poll(() => Boolean(socket)).toBe(true)
  if (tekstgrootte) await page.evaluate(g => { document.documentElement.style.fontSize = g }, tekstgrootte)
  return event => socket.send(JSON.stringify(event))
}

const breedtes = page => page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, venster: window.innerWidth }))
const kader = page => page.locator('.chat-input-wrap').boundingBox()

for (const tekstgrootte of [null, '200%']) {
  test.describe(`verbruik op 390x844${tekstgrootte ? ' met de tekst op 200%' : ''} (#1463)`, () => {
    test.use({ viewport: { width: 390, height: 844 } })

    test('geen regel in de voet, de melding boven het invoerveld en een menu-item Verbruik', async ({ page }) => {
      const stuur = await openChat(page, tekstgrootte)
      const voor = await kader(page)

      stuur({ type: 'usage', ...stand(85, 7) })
      const melding = page.locator('#verbruik-melding')
      await expect(melding).toHaveText('Bijna op: nog ongeveer 7 vragen vandaag. Zware vragen kosten meer.')

      // Geen meter in de voet, en het invoerkader staat nog op dezelfde plek.
      await expect(page.locator('.chat-input-footer .usage-meter')).toHaveCount(0)
      expect(await kader(page)).toEqual(voor)
      const { scroll, venster } = await breedtes(page)
      expect(scroll).toBe(venster)
      const vak = await melding.boundingBox()
      expect(vak.x).toBeGreaterThanOrEqual(0)
      expect(vak.x + vak.width).toBeLessThanOrEqual(venster)

      await page.getByRole('button', { name: 'Meer acties' }).click()
      const item = page.getByRole('button', { name: /^Verbruik/ })
      const tik = await item.boundingBox()
      expect(tik.height).toBeGreaterThanOrEqual(44)
      expect(tik.width).toBeGreaterThanOrEqual(44)
      await item.click()
      const balk = page.locator('#navbar-verbruik [role="progressbar"]')
      await expect(balk).toHaveAttribute('aria-valuenow', '85')
      await expect(balk).toHaveAttribute('aria-valuetext', '85 procent van het dagbudget gebruikt, nog ongeveer 7 vragen')
      expect((await breedtes(page)).scroll).toBe(venster)
    })

    test('op 100% de rode melding en een verstuurknop die zegt waarom', async ({ page }) => {
      const stuur = await openChat(page, tekstgrootte)
      stuur({ type: 'usage', ...stand(100, 0), melding: 'Je hebt het budget voor vandaag bereikt.' })
      await expect(page.locator('#verbruik-melding')).toHaveText('Je hebt het budget voor vandaag bereikt.')
      const verstuur = page.getByRole('button', { name: 'Verstuur bericht' })
      await expect(verstuur).toHaveAttribute('aria-disabled', 'true')
      await expect(verstuur).toHaveAttribute('aria-describedby', 'verbruik-melding')
      const { scroll, venster } = await breedtes(page)
      expect(scroll).toBe(venster)
    })
  })
}

test.describe('verbruik op desktop (#1463)', () => {
  test.use({ viewport: { width: 1280, height: 800 } })

  test('een meter links van de tekenteller, met details achter het percentage', async ({ page }) => {
    const stuur = await openChat(page)
    stuur({ type: 'usage', ...stand(62, 28) })
    const balk = page.locator('.chat-input-footer [role="progressbar"]')
    await expect(balk).toHaveAttribute('aria-valuetext', '62 procent van het dagbudget gebruikt, nog ongeveer 28 vragen')
    await expect(page.locator('#verbruik-melding')).toHaveCount(0)
    const knop = page.locator('.usage-meter-knop')
    expect((await knop.boundingBox()).x).toBeLessThan((await page.locator('.send-btn').boundingBox()).x)
    await knop.click()
    await expect(page.locator('#verbruik-popover')).toContainText('Vragen in dit gesprek')
    await expect(page.locator('#verbruik-popover dd').last()).toHaveText('morgen')
    await page.keyboard.press('Escape')
    await expect(page.locator('#verbruik-popover')).toHaveCount(0)
    const { scroll, venster } = await breedtes(page)
    expect(scroll).toBe(venster)
  })
})
