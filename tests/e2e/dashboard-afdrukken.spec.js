// #1412, #1444: een afgedrukt dashboard van een breed venster. Chart.js zet de canvasmaat inline in px; afdrukUitklap.js
// zet elke grafiek bij `beforeprint` op de breedte die hij op papier heeft en bij `afterprint` terug op zijn schermmaat.
// De vitest-test (frontend/src/__tests__/dashboardAfdrukGrafiek.test.js) dekt de rekenregel in jsdom; hier gaat het om
// wat Chromium ervan maakt bij een echte pdf: `page.pdf` vuurt zelf `beforeprint` en `afterprint`.
//
// Een eigen `afterprint`-luisteraar uit een init-script loopt vóór die van de app (eerder geregistreerd), dus hij ziet
// de canvasmaat zoals die op papier stond. Getoetst: geen canvas is breder dan A4 min 2x 10 mm marge (718 px), elke
// grafiek houdt zijn schermhoogte (vóór #1444 kromp 240 px naar ~124 px) en vult zijn houder (geen halve lege kaart),
// en na `afterprint` heeft elke grafiek weer zijn schermmaat (1350 px breed bij een venster van 1440 px).
//
// De dashboardladingen zijn de fixtures van de vitest-tests (frontend/src/__tests__/fixtures/dashboards.json), zodat de
// meting niets van DUO nodig heeft. Niet in CI. Draaien: `npx playwright test dashboard-afdrukken`
// (playwright.config.js), of tegen een app op een eigen poort met een config die `baseURL` daarop zet.
import { readFileSync } from 'node:fs'
import { test, expect } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const DASHBOARDS = JSON.parse(readFileSync(new URL('../../frontend/src/__tests__/fixtures/dashboards.json', import.meta.url)))
const INSTELLING = DASHBOARDS.regio.instelling
const STORAGE_ONBOARDED = 'openEDUdata_onboarded'
// A4 (210 mm) min twee marges van 10 mm, bij 96 dpi.
const PAGINA_MIN_MARGE = Math.floor(((210 - 2 * 10) / 25.4) * 96)

async function nabootsen(page) {
  // De dashboards staan lokaal standaard uit (ENABLE_DASHBOARDS); hun ladingen zijn hier toch nagebootst.
  await page.route(/\/api\/config(\?|$)/, async route => {
    const antwoord = await route.fetch()
    route.fulfill({ response: antwoord, json: { ...(await antwoord.json()), dashboards_enabled: true } })
  })
  await page.route(/\/api\/instellingen(\?|$)/, route => route.fulfill({ json: [{ naam: INSTELLING, type: 'hbo', aliassen: [] }] }))
  await page.route(/\/api\/dashboard\/[a-z_]+\?/, route => {
    const soort = new URL(route.request().url()).pathname.split('/').at(-1)
    return route.fulfill({ json: DASHBOARDS[soort] ?? { instelling: INSTELLING } })
  })
  await page.addInitScript(sleutel => localStorage.setItem(sleutel, '1'), STORAGE_ONBOARDED)
}

// De maat van elk dashboardcanvas: de inline maat van Chart.js en de hoogte van de houder eromheen.
function meetCanvassen() {
  return [...document.querySelectorAll('.dashboard-content .chart-card canvas')].map(c => ({
    breedte: parseFloat(c.style.width),
    hoogte: parseFloat(c.style.height),
    houder: c.parentElement.getBoundingClientRect().height,
  }))
}

test.describe('een afgedrukt dashboard (#1412, #1444)', () => {
  test.use({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' })

  test('Landelijk: op papier binnen de paginabreedte met de schermhoogte, daarna weer op schermmaat', async ({ page }) => {
    await page.addInitScript(`(${() => {
      window.__afdruk = { voor: 0, papier: null }
      window.addEventListener('beforeprint', () => { window.__afdruk.voor += 1 })
      window.addEventListener('afterprint', () => { window.__afdruk.papier = window.__meetCanvassen() })
    }})()`)
    await page.addInitScript(`window.__meetCanvassen = ${meetCanvassen.toString()}`)
    await nabootsen(page)
    await page.goto(`/dashboards?${new URLSearchParams({ id: '__builtin_nationaal__', instelling: INSTELLING })}`)
    await handleLoginIfNeeded(page)
    const canvassen = page.locator('.dashboard-content .chart-card canvas')
    await expect(canvassen.first()).toBeVisible()

    const scherm = await page.evaluate(() => window.__meetCanvassen())
    expect(scherm.length).toBeGreaterThan(0)
    // De brede grafiek die vóór #1412 rechts van de pagina liep.
    expect(Math.max(...scherm.map(c => c.breedte))).toBe(1350)

    await page.pdf({ format: 'A4', margin: { top: '10mm', right: '10mm', bottom: '10mm', left: '10mm' } })
    const { voor, papier } = await page.evaluate(() => window.__afdruk)
    expect(voor, 'Chromium vuurde geen beforeprint').toBeGreaterThan(0)
    expect(papier).toHaveLength(scherm.length)
    papier.forEach((p, i) => {
      expect(p.breedte, `canvas ${i}: breedte op papier`).toBeLessThanOrEqual(PAGINA_MIN_MARGE)
      expect(p.hoogte, `canvas ${i}: hoogte op papier`).toBe(scherm[i].hoogte)
      // Geen halve lege kaart: het canvas vult de houder met de vaste grafiekhoogte.
      expect(p.houder - p.hoogte, `canvas ${i}: lege ruimte onder de grafiek`).toBeLessThanOrEqual(1)
    })

    // Na afterprint weer de schermmaat.
    await expect.poll(() => page.evaluate(() => window.__meetCanvassen().map(c => [c.breedte, c.hoogte])))
      .toEqual(scherm.map(c => [c.breedte, c.hoogte]))
  })
})
