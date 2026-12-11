// Het chatdocument is nooit hoger dan het venster (#1648). De koppen "Jouw vraag"/"Antwoord" per beurt zijn .sr-only
// (position: absolute); zonder gepositioneerde voorouder lagen ze in het document op hun plek in de volle
// berichtenlijst. Het document werd dan hoger dan het venster: "Scroll naar beneden", een wieltik of een veeg met de lijst
// onderaan schoof de pagina een leeg vlak in en het invoerveld uit beeld. Gemeten in de gebouwde app; de chat-socket is
// nagebootst en geeft per vraag een vast antwoord, zonder LLM. Niet in CI. Draaien tegen een app op een eigen poort:
// `E2E_BASE_URL=http://127.0.0.1:<poort> npx playwright test chat-documenthoogte` (playwright.config.js).
import { test, expect } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const VRAGEN = [
  'Hoeveel studenten telde het mbo?',
  'En het hbo?',
  'En het wo?',
  'Hoe verhouden die drie zich tot elkaar?',
]

// Lang genoeg dat vier beurten de lijst op elk venster laten overlopen.
const TEKST = Array.from({ length: 6 }, (_, i) =>
  `Alinea ${i + 1}: het aantal ingeschreven studenten groeide in de periode die de tabel toont licht, met de meeste ` +
  'studenten in de Randstad en een kleine daling in de krimpregio\'s aan de randen van het land.').join('\n\n')

const nabootsSocket = page => page.routeWebSocket(/\/api\/chat/, ws => ws.onMessage(tekst => {
  const bericht = JSON.parse(tekst)
  if (bericht.action === 'ping') ws.send(JSON.stringify({ type: 'pong' }))
  if (bericht.action !== 'message') return
  for (const ev of [
    { type: 'message_start' },
    { type: 'text_delta', content: TEKST },
    { type: 'message_end', content: TEKST, bronnen: ['CBS StatLine 85423NED, Studenten; onderwijssoort'] },
  ]) ws.send(JSON.stringify(ev))
}))

async function stuur(page, vraag) {
  const vragen = page.locator('.message.user')
  const eerder = await vragen.count()
  const veld = page.locator('textarea.chat-input')
  await veld.fill(vraag)
  await veld.press('Enter')
  await expect(vragen).toHaveCount(eerder + 1)
  await expect(page.getByRole('button', { name: 'Verstuur bericht' })).toBeVisible()
}

// De stand van document, lijst en invoerveld in één meting.
const meet = page => page.evaluate(() => {
  const lijst = document.querySelector('.chat-messages')
  const veld = document.querySelector('textarea.chat-input').getBoundingClientRect()
  return {
    documentHoogte: document.documentElement.scrollHeight,
    vensterHoogte: window.innerHeight,
    scrollY: window.scrollY,
    lijstOnderaan: lijst.scrollHeight - lijst.scrollTop - lijst.clientHeight <= 2,
    veldInBeeld: veld.top >= 0 && veld.bottom <= window.innerHeight,
  }
})

// Hier toetsen we dat er niets beweegt: er komt geen gebeurtenis om op te wachten, dus een vaste pauze waarin een
// verschuiving van het document (wiel of veeg) zich zou laten zien.
const naRust = page => page.waitForTimeout(600)

async function staatStil(page) {
  const stand = await meet(page)
  expect(stand.scrollY, 'het document scrolde mee').toBe(0)
  expect(stand.veldInBeeld, 'het invoerveld ligt niet volledig in beeld').toBe(true)
}

for (const viewport of [{ width: 390, height: 844 }, { width: 844, height: 390 }, { width: 1280, height: 800 }]) {
  test.describe(`chatdocument op ${viewport.width}x${viewport.height} (#1648)`, () => {
    test.use({ viewport, hasTouch: true })

    test.beforeEach(async ({ page }) => {
      // Alle bronnen live: de melding over een bron die niet antwoordt (#1620) komt boven de chat en is een eigen
      // zaak; zonder deze stub hangt de meting af van de live bronnen van dat moment.
      await page.route('**/api/bronstatus', route => route.fulfill({ json: { niet_live: [] } }))
      await nabootsSocket(page)
      await page.goto('/chat')
      await handleLoginIfNeeded(page)
      for (const vraag of VRAGEN) await stuur(page, vraag)
      // De koppen per beurt blijven in de toegankelijkheidsboom.
      await expect(page.getByRole('heading', { name: 'Jouw vraag', exact: true })).toHaveCount(VRAGEN.length)
      await expect(page.getByRole('heading', { name: 'Antwoord', exact: true })).toHaveCount(VRAGEN.length)
    })

    test('het document is precies zo hoog als het venster', async ({ page }) => {
      const stand = await meet(page)
      expect(stand.documentHoogte).toBe(stand.vensterHoogte)
    })

    test('"Scroll naar beneden" scrolt alleen de lijst', async ({ page }) => {
      await page.locator('.chat-messages').evaluate(lijst => { lijst.scrollTop = 0 })
      const knop = page.getByRole('button', { name: 'Scroll naar beneden' })
      await expect(knop).toBeVisible()
      if (viewport.width < 1024) await knop.tap()
      else await knop.click()
      await expect.poll(async () => (await meet(page)).lijstOnderaan).toBe(true)
      await staatStil(page)
    })

    test('een wieltik met de lijst onderaan scrolt de pagina niet', async ({ page }) => {
      await page.locator('.chat-messages').evaluate(lijst => { lijst.scrollTop = lijst.scrollHeight })
      await expect.poll(async () => (await meet(page)).lijstOnderaan).toBe(true)
      const lijst = await page.locator('.chat-messages').boundingBox()
      await page.mouse.move(lijst.x + lijst.width / 2, lijst.y + lijst.height / 2)
      await page.mouse.wheel(0, 600)
      await naRust(page)
      await staatStil(page)
    })

    test('een veeg van 600 px met de lijst onderaan scrolt de pagina niet', async ({ page }) => {
      const gesprek = page.locator('.chat-messages')
      await gesprek.evaluate(lijst => { lijst.scrollTop = lijst.scrollHeight })
      await expect.poll(async () => (await meet(page)).lijstOnderaan).toBe(true)
      // Twee frames: de nieuwe scrollTop moet bij de compositor zijn voordat de vinger neerkomt.
      await page.evaluate(() => new Promise(klaar => requestAnimationFrame(() => requestAnimationFrame(klaar))))
      // Een aanraakveeg via losse touch-events (Chromium); Input.synthesizeScrollGesture met touch scrolt headless
      // niets. De vinger gaat in stappen van 20 px 600 px omhoog, vanaf onder in de lijst. Zonder de fix schoof deze
      // veeg het document 750 tot 900 px op; of dezelfde veeg headless ook de lijst zelf schuift, wisselt per run, dus
      // dat toetsen we hier niet.
      const lijst = await gesprek.boundingBox()
      const x = Math.round(lijst.x + lijst.width / 2), y = Math.round(lijst.y + lijst.height - 10)
      const cdp = await page.context().newCDPSession(page)
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] })
      for (let stap = 1; stap <= 30; stap++) {
        await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x, y: y - stap * 20 }] })
      }
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
      await naRust(page)
      await staatStil(page)
    })
  })
}
