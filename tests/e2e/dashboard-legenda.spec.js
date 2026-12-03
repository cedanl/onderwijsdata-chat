// #1364: de legenda van een dashboardgrafiek is een rij knoppen boven het canvas (Grafiek), met het toetsenbord te
// bedienen (WCAG 2.1.1). De vitest-tests (frontend/src/__tests__/dashboardGrafiekLegenda.test.js, dashboardLegenda.test.js)
// dekken knoppen en zichtbaarheid in jsdom; hier gaat het om wat de browser ervan maakt: alleen Tab en Enter zetten een
// reeks uit en weer aan (het canvas verandert en komt terug), de knoppen zijn op 390 px ten minste 24x24 px zonder
// zijwaarts scrollen, en axe vindt niets in de legenda's van Mijn instelling, Arbeidsmarkt en Landelijk.
//
// De dashboardladingen zijn de fixtures van de vitest-tests (frontend/src/__tests__/fixtures/dashboards.json), zodat de
// meting niets van DUO nodig heeft. Niet in CI. Draaien: `npx playwright test dashboard-legenda`
// (playwright.config.js), of tegen een app op een eigen poort met een config die `baseURL` daarop zet. axe-core komt
// uit frontend/node_modules.
import { readFileSync } from 'node:fs'
import { test, expect } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const DASHBOARDS = JSON.parse(readFileSync(new URL('../../frontend/src/__tests__/fixtures/dashboards.json', import.meta.url)))
const INSTELLING = DASHBOARDS.regio.instelling
const AXE_TAGS = ['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']
const STORAGE_ONBOARDED = 'openEDUdata_onboarded'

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

const link = id => `/dashboards?${new URLSearchParams({ id, instelling: INSTELLING })}`

async function open(page, id) {
  await nabootsen(page)
  await page.goto(link(id))
  await handleLoginIfNeeded(page)
  await expect(page.locator('.db-legenda').first()).toBeVisible()
}

// De kaart "Ingeschrevenen per jaar" van Mijn instelling: de eigen lijn tussen de peers.
const ingeschrevenen = page => page.locator('.chart-card').filter({ has: page.locator('.chart-title', { hasText: /^Ingeschrevenen per jaar$/ }) })

test.describe('de legenda werkt met het toetsenbord (#1364)', () => {
  test.use({ viewport: { width: 1366, height: 768 }, reducedMotion: 'reduce' })

  test('Tab naar de knop van de eigen instelling, Enter zet de lijn uit, nog een Enter weer aan', async ({ page }) => {
    await open(page, '__builtin_mijn_instelling__')
    const kaart = ingeschrevenen(page)
    const knop = kaart.getByRole('button', { name: INSTELLING, exact: true })
    const canvas = kaart.locator('canvas')
    await expect(knop).toHaveAttribute('aria-pressed', 'true')
    await canvas.scrollIntoViewIfNeeded()
    const voor = await canvas.screenshot()

    // Alleen het toetsenbord: Tab tot de knop de focus heeft.
    await page.locator('body').focus()
    let gevonden = false
    for (let i = 0; i < 400 && !gevonden; i++) {
      await page.keyboard.press('Tab')
      gevonden = await knop.evaluate(el => el === document.activeElement)
    }
    expect(gevonden).toBe(true)

    await page.keyboard.press('Enter')
    await expect(knop).toHaveAttribute('aria-pressed', 'false')
    await expect.poll(async () => (await canvas.screenshot()).equals(voor)).toBe(false)

    await page.keyboard.press('Enter')
    await expect(knop).toHaveAttribute('aria-pressed', 'true')
    await expect.poll(async () => (await canvas.screenshot()).equals(voor)).toBe(true)
  })
})

test.describe('op een telefoon (#1364)', () => {
  test.use({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' })

  test('elke legendaknop is ten minste 24x24 px, en de pagina scrolt niet zijwaarts', async ({ page }) => {
    await open(page, '__builtin_mijn_instelling__')
    const knoppen = page.locator('.db-legenda button')
    expect(await knoppen.count()).toBeGreaterThan(0)
    for (const knop of await knoppen.all()) {
      await knop.scrollIntoViewIfNeeded()
      const vak = await knop.boundingBox()
      expect(vak.width, await knop.textContent()).toBeGreaterThanOrEqual(24)
      expect(vak.height, await knop.textContent()).toBeGreaterThanOrEqual(24)
    }
    const { scrollWidth, clientWidth } = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      clientWidth: document.documentElement.clientWidth,
    }))
    expect(scrollWidth).toBeLessThanOrEqual(clientWidth)
  })
})

test.describe('axe vindt niets in de legenda (#1364)', () => {
  test.use({ viewport: { width: 1366, height: 768 } })

  for (const [naam, id] of [
    ['Mijn instelling', '__builtin_mijn_instelling__'],
    ['Arbeidsmarkt', '__builtin_arbeidsmarkt__'],
    ['Landelijk', '__builtin_nationaal__'],
  ]) {
    test(naam, async ({ page }) => {
      await open(page, id)
      await page.addScriptTag({ path: 'frontend/node_modules/axe-core/axe.min.js' })
      const resultaat = await page.evaluate(async tags => {
        const { violations } = await window.axe.run(document.querySelector('.dashboard-content'), { runOnly: { type: 'tag', values: tags } })
        return violations.map(v => ({
          id: v.id,
          legenda: v.nodes.filter(n => n.target.some(t => String(t).includes('db-legenda'))).map(n => n.html),
        }))
      }, AXE_TAGS)
      // Elke regel die axe op de pagina vindt, staat in de uitvoer: vergelijk die met main (#1364, criterium 13).
      console.log(`axe ${naam}: ${JSON.stringify(resultaat.map(v => v.id))}`)
      expect(resultaat.filter(v => v.legenda.length)).toEqual([])
      // In elke legenda een knop met een naam en aria-pressed.
      for (const knop of await page.locator('.db-legenda button').all()) {
        await expect(knop).toHaveAttribute('aria-pressed', /^(true|false)$/)
        expect((await knop.textContent()).trim()).not.toBe('')
      }
    })
  }
})
