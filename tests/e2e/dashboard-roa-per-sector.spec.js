// #1541: het dashboard Arbeidsmarkt en zijn galerijkaart tonen het oordeel van ROA per opleidingssector, geen eigen
// label. Getoetst in Chromium, met een hbo- en een mbo-lading: nergens "Schaarste", "Evenwicht", "Overaanbod",
// "Aansluiting per sector" of "drempel"; de ROA-tabel toont de typering als woord in de kleur van haar oordeel
// (oordeelKleur, ten minste 4,5:1 tegen de kaart, #905), de bronregel (ROA AIS tot 2030, editie, regio) en de noot dat
// het een oordeel per opleidingssector is, niet per instelling. De vitest-tests (dashboardRoaPerSector.test.js,
// dashboardMiniatuur.test.js) dekken hetzelfde in jsdom; hier gaat het om de echte pagina en de berekende kleuren.
//
// De ladingen zijn de fixtures van de vitest-tests: dashboards.json (Hogeschool Utrecht, hbo) en arbeidsmarktMbo.js
// (ROC van Twente, mbo, met de echte ROA-typeringen van Twente). Niet in CI. Draaien: `npx playwright test
// dashboard-roa-per-sector` (playwright.config.js), of tegen een app op een eigen poort: `E2E_BASE_URL=
// http://127.0.0.1:<poort> npx playwright test dashboard-roa-per-sector`.
import { readFileSync } from 'node:fs'
import { test, expect } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'
import { ARBEIDSMARKT_MBO } from '../../frontend/src/__tests__/fixtures/arbeidsmarktMbo.js'

const DASHBOARDS = JSON.parse(readFileSync(new URL('../../frontend/src/__tests__/fixtures/dashboards.json', import.meta.url)))
const STORAGE_ONBOARDED = 'openEDUdata_onboarded'
const ARBEIDSMARKT = '__builtin_arbeidsmarkt__'
const TITEL = 'Arbeidsmarktperspectief tot 2030 per sector (ROA)'
const OORDEELWOORDEN = ['Schaarste', 'Evenwicht', 'Overaanbod', 'Aansluiting per sector', 'drempel']
const HBO = DASHBOARDS.arbeidsmarktmatch
const MBO = ARBEIDSMARKT_MBO

async function nabootsen(page, lading, type) {
  // De dashboards staan lokaal standaard uit (ENABLE_DASHBOARDS); hun ladingen zijn hier nagebootst.
  await page.route(/\/api\/config(\?|$)/, async route => {
    const antwoord = await route.fetch()
    route.fulfill({ response: antwoord, json: { ...(await antwoord.json()), dashboards_enabled: true } })
  })
  await page.route(/\/api\/instellingen(\?|$)/, route => route.fulfill({ json: [{ naam: lading.instelling, type, aliassen: [] }] }))
  await page.route(/\/api\/dashboard\/[a-z_]+\?/, route => {
    const soort = new URL(route.request().url()).pathname.split('/').at(-1)
    const ladingen = { ...DASHBOARDS, regio: { ...DASHBOARDS.regio, instelling: lading.instelling }, arbeidsmarktmatch: lading }
    return route.fulfill({ json: ladingen[soort] ?? { instelling: lading.instelling } })
  })
  await page.addInitScript(sleutel => localStorage.setItem(sleutel, '1'), STORAGE_ONBOARDED)
}

// De contrastverhouding van twee CSS-kleuren ("rgb(4, 120, 87)"), zoals WCAG 1.4.3 haar rekent.
function contrast(a, b) {
  const lum = kleur => {
    const [r, g, bl] = kleur.match(/\d+(\.\d+)?/g).slice(0, 3).map(Number).map(c => {
      const s = c / 255
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
    })
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl
  }
  const [l1, l2] = [lum(a), lum(b)].sort((x, y) => y - x)
  return (l1 + 0.05) / (l2 + 0.05)
}

for (const [niveau, lading, type, regio] of [['hbo', HBO, 'hbo', 'Midden-Utrecht'], ['mbo', MBO, 'mbo', 'Twente']]) {
  test.describe(`${niveau}: ${lading.instelling}`, () => {
    test.use({ viewport: { width: 1366, height: 900 }, reducedMotion: 'reduce' })

    test('het dashboard toont het ROA-oordeel per sector bovenaan, zonder eigen oordeelwoord', async ({ page }) => {
      await nabootsen(page, lading, type)
      await page.goto(`/dashboards?${new URLSearchParams({ id: ARBEIDSMARKT, instelling: lading.instelling })}`)
      await handleLoginIfNeeded(page)
      const inhoud = page.locator('.dashboard-content')
      await expect(inhoud.locator('table.db-roa-sector')).toBeVisible({ timeout: 60_000 })
      await expect(inhoud.locator('.db-sectiekop h2').first()).toHaveText(TITEL)

      const tekst = await inhoud.innerText()
      for (const woord of OORDEELWOORDEN) expect(tekst).not.toContain(woord)

      // De bronregel en de noot.
      await expect(inhoud.locator('.db-roa-bron')).toHaveText(`Bron: ROA AIS tot 2030, editie 2026; regio: arbeidsmarktregio ${regio} en Nederland.`)
      await expect(inhoud).toContainText('oordeel van ROA per opleidingssector, niet per instelling')

      // Elke typering staat er als woord, in een kleur met ten minste 4,5:1 tegen de kaart.
      const typeringen = inhoud.locator('table.db-roa-sector td span')
      expect(await typeringen.count()).toBeGreaterThan(10)
      const metingen = await typeringen.evaluateAll(spans => spans.map(span => {
        let el = span
        let achtergrond = 'rgba(0, 0, 0, 0)'
        while (el && /rgba\(0, 0, 0, 0\)|transparent/.test(achtergrond)) {
          achtergrond = getComputedStyle(el).backgroundColor
          el = el.parentElement
        }
        return { woord: span.textContent, kleur: getComputedStyle(span).color, achtergrond }
      }))
      for (const { woord, kleur, achtergrond } of metingen) {
        expect(woord).toMatch(/^(zeer goed|goed|redelijk|matig|slecht|zeer slecht)$/)
        expect(contrast(kleur, achtergrond), `${woord}: ${kleur} op ${achtergrond}`).toBeGreaterThanOrEqual(4.5)
      }
      await page.screenshot({ path: test.info().outputPath(`arbeidsmarkt-${niveau}.png`), fullPage: false })
    })

    test('de galerijkaart toont hetzelfde, zonder eigen oordeelwoord', async ({ page }) => {
      await nabootsen(page, lading, type)
      await page.goto(`/dashboards?${new URLSearchParams({ instelling: lading.instelling })}`)
      await handleLoginIfNeeded(page)
      const kaart = page.locator(`.wb-card[data-wb-id="${ARBEIDSMARKT}"]`)
      await kaart.scrollIntoViewIfNeeded()
      const miniatuur = kaart.locator('.wb-miniatuur')
      await expect(miniatuur.locator('table.db-roa-sector')).toBeAttached({ timeout: 60_000 })
      await expect(miniatuur).toContainText(TITEL)
      await expect(miniatuur).toContainText(regio)
      // De kaart zelf: titel, omschrijving en de uitsnede.
      const tekst = await kaart.textContent()
      for (const woord of OORDEELWOORDEN) expect(tekst).not.toContain(woord)
    })
  })
}
