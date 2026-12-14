// De bronstatusmelding (#1057) ligt vast onder de navigatie, over de pagina (#1620). Als blok tussen navigatie en inhoud
// maakte ze de chat (venster min navigatie hoog) hoger dan het venster: het invoerveld en de voettekst vielen eronder,
// na scrollen lag de melding onder de navigatie en haar verschijnen schoof de pagina omlaag. Gemeten in de gebouwde app
// met een nagebootste `/api/bronstatus`; geen LLM, geen live bron. Niet in CI. Draaien tegen een app op een eigen
// poort: `E2E_BASE_URL=http://127.0.0.1:<poort> npx playwright test bronstatus-plaats` (playwright.config.js).
import { test, expect } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const TEKST = 'DUO is op dit moment niet bereikbaar. Antwoorden die DUO-data nodig hebben kunnen falen of ontbreken.'
const MELDING = { niet_live: [{ bron: 'duo', naam: 'DUO', tekst: TEKST, laatst_live: null }] }

const VIEWPORTS = [
  { width: 1440, height: 900 },
  { width: 1280, height: 720 },
  { width: 1024, height: 768 },
  { width: 390, height: 844 },
  { width: 844, height: 390 },
]

// Het antwoord komt pas als `poort` vervuld is: zo verschijnt de melding nadat de pagina er staat, zoals bij een trage
// meting.
function nabootsMelding(page, poort = Promise.resolve()) {
  return page.route('**/api/bronstatus', async route => {
    await poort
    await route.fulfill({ json: MELDING })
  })
}

// De chat staat er: de lazy pagina is geladen en het invoerveld is zichtbaar.
const chatKlaar = page => expect(page.locator('textarea.chat-input')).toBeVisible()

// Een rechthoek ligt helemaal in het venster.
const inBeeld = (vak, venster) =>
  vak.x >= 0 && vak.y >= 0 && vak.x + vak.width <= venster.width + 0.5 && vak.y + vak.height <= venster.height + 0.5

// Wat er op het midden van de melding ligt: de melding zelf, of iets erboven (de navigatie).
const bovensteOpMelding = page => page.evaluate(() => {
  const vak = document.querySelector('.bronstatus-melding').getBoundingClientRect()
  const el = document.elementFromPoint(vak.x + vak.width / 2, vak.y + vak.height / 2)
  if (!el) return 'buiten beeld'
  return el.closest('.bronstatus-melding') ? 'melding' : `${el.tagName}.${el.className}`
})

for (const viewport of VIEWPORTS) {
  test.describe(`bronstatusmelding op /chat, ${viewport.width}x${viewport.height} (#1620)`, () => {
    test.use({ viewport })

    test.beforeEach(async ({ page }) => {
      await nabootsMelding(page)
      await page.goto('/chat')
      await handleLoginIfNeeded(page)
      await chatKlaar(page)
      await expect(page.locator('.bronstatus-melding')).toHaveText(TEKST)
    })

    test('het document is precies zo hoog als het venster; invoerveld en voettekst staan in beeld', async ({ page }) => {
      const hoogte = await page.evaluate(() => [document.documentElement.scrollHeight, window.innerHeight])
      expect(hoogte[0]).toBe(hoogte[1])
      expect(inBeeld(await page.locator('textarea.chat-input').boundingBox(), viewport)).toBe(true)
      // De voettekst met "Privacy-informatie · Feedback" staat alleen op een breed scherm onder het invoerveld.
      const voet = page.locator('.chat-disclaimer')
      if (await voet.count()) expect(inBeeld(await voet.boundingBox(), viewport)).toBe(true)
      expect(inBeeld(await page.getByRole('button', { name: 'Verstuur bericht' }).boundingBox(), viewport)).toBe(true)
    })

    test('de melding dekt het invoerveld en de verstuurknop niet af', async ({ page }) => {
      const melding = await page.locator('.bronstatus').boundingBox()
      for (const doel of [page.locator('textarea.chat-input'), page.getByRole('button', { name: 'Verstuur bericht' })]) {
        const vak = await doel.boundingBox()
        expect(vak.y, 'het doel ligt onder de melding').toBeGreaterThanOrEqual(melding.y + melding.height)
      }
    })

    test('na scrollen en na focus in het invoerveld ligt de melding boven, niet onder de navigatie', async ({ page }) => {
      await page.mouse.move(viewport.width / 2, viewport.height / 2)
      await page.mouse.wheel(0, 800)
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
      expect(await bovensteOpMelding(page)).toBe('melding')
      await page.locator('textarea.chat-input').focus()
      expect(await bovensteOpMelding(page)).toBe('melding')
      expect(await page.evaluate(() => window.scrollY)).toBe(0)
    })
  })
}

test.describe('bronstatusmelding op de andere pagina\'s (#1620)', () => {
  for (const pad of ['/', '/rapporten', '/dashboards', '/privacy']) {
    test(`${pad} toont de melding met dezelfde tekst`, async ({ page }) => {
      await nabootsMelding(page)
      await page.goto(pad)
      await handleLoginIfNeeded(page)
      const melding = page.locator('.bronstatus-melding')
      await expect(melding).toHaveText(TEKST)
      await expect(melding).toBeInViewport({ ratio: 1 })
      expect(await bovensteOpMelding(page)).toBe('melding')
    })
  }
})

for (const pad of ['/chat', '/']) {
  test(`het verschijnen van de melding verschuift niets op ${pad} (#1620)`, async ({ page }) => {
    // Alle layout-shifts vanaf de navigatie, ook die met hadRecentInput, zoals de mobiel-audit meet.
    await page.addInitScript(() => {
      window.__verschuivingen = []
      new PerformanceObserver(lijst => {
        for (const item of lijst.getEntries()) {
          const main = document.querySelector('main')
          window.__verschuivingen.push({
            waarde: item.value,
            tijd: item.startTime,
            inMain: item.sources.some(b => b.node && main?.contains(b.node)),
            bronnen: item.sources.map(b => `${b.node?.nodeName}.${b.node?.className || ''}`),
          })
        }
      }).observe({ type: 'layout-shift', buffered: true })
    })
    let laatMelden
    await nabootsMelding(page, new Promise(klaar => { laatMelden = klaar }))
    await page.goto(pad)
    await handleLoginIfNeeded(page)
    if (pad === '/chat') await chatKlaar(page)
    else await expect(page.locator('.hero')).toBeVisible()
    const main = page.locator('main')
    const voor = await main.boundingBox()
    // Alleen wat er gebeurt vanaf het antwoord telt: het laden van de pagina zelf is een andere zaak.
    const vanaf = await page.evaluate(() => performance.now())
    laatMelden()
    await expect(page.locator('.bronstatus-melding')).toHaveText(TEKST)
    // Twee frames: een verschuiving door de melding is dan gemeten.
    await page.evaluate(() => new Promise(klaar => requestAnimationFrame(() => requestAnimationFrame(klaar))))
    const na = await main.boundingBox()
    expect(na.y, 'main schoof omlaag').toBe(voor.y)
    expect(na.height).toBe(voor.height)
    const opMain = await page.evaluate(sinds => window.__verschuivingen.filter(v => v.inMain && v.tijd >= sinds), vanaf)
    expect(opMain).toEqual([])
  })
}

test('zonder melding neemt de lege regio geen ruimte in (#1620)', async ({ page }) => {
  await page.route('**/api/bronstatus', route => route.fulfill({ json: { niet_live: [] } }))
  await page.goto('/chat')
  await handleLoginIfNeeded(page)
  await chatKlaar(page)
  const regio = page.locator('.bronstatus[role="status"]')
  await expect(regio).toHaveCount(1)
  await expect(regio).toBeEmpty()
  expect(await regio.boundingBox()).toBeNull()
})
