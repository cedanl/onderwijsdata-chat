// #1649: op een telefoon bleef een liggende staafgrafiek in een gesprek uit de lade 340 px hoog, met over elkaar lopende
// namen en waardelabels van 3-5 px (follow-up van #1516). Oorzaak: Plotly.Plots.resize doet `delete gd.layout.height`
// op het layout-object dat PlotlyFigure zelf onthoudt, en de volgende render las daar de hoogte uit. Welke weg (lade,
// herladen) het trof, hing af van wanneer Plotly laadde. Nu moet de grafiek via de lade, Zoeken (Ctrl+K), "Ga verder
// met" en na herladen even hoog zijn, minstens categorieën x 2 regels x 14 px, zonder overlappende namen. Vanaf 600 px
// blijft de opgeslagen layout.height (of 340 zonder) staan.
//
// Gemeten in de gebouwde app; het gesprek staat via de API in de database, zonder LLM. Niet in CI. Draaien tegen een
// app op een eigen poort: `E2E_BASE_URL=http://127.0.0.1:<poort> npx playwright test mobiel-liggende-staven`
// (playwright.config.js).
import { test, expect, devices } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const telefoon = naam => (({ defaultBrowserType: _, ...apparaat }) => apparaat)(devices[naam])
const APPARATEN = {
  '390x844': telefoon('iPhone 14'),
  '360x740': { viewport: { width: 360, height: 740 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true },
}
const NAMEN_RIJ = 14

const naam = i => `Hogeschool voor Toegepaste Wetenschappen en Kunsten in de Randstad, vestiging ${i + 1}`
function liggend(n, layout = {}) {
  const namen = Array.from({ length: n }, (_, i) => naam(i))
  const waarden = namen.map((_, i) => 40 + ((i * 7) % 23))
  return {
    data: [{
      type: 'bar', orientation: 'h', x: waarden, y: namen, text: waarden.map(String), textposition: 'auto',
      hovertext: namen.map((nm, i) => `${nm}: ${waarden[i]}`), hoverinfo: 'text', marker: { color: '#3D68EC' },
    }],
    layout: { title: { text: 'Studenten per hogeschool' }, yaxis: { autorange: 'reversed' }, ...layout },
  }
}

// Een gesprek met één vraag en een antwoord met de grafiek, opgeslagen zoals de chat het opslaat. De titel is uniek:
// zonder login delen de tests één lokale gebruiker.
async function bewaarGesprek(page, figuur) {
  const id = crypto.randomUUID()
  const titel = `Staven ${id.slice(0, 8)}`
  const messages = [
    { role: 'user', id: `${id}-v`, content: 'Toon de studenten per hogeschool.' },
    { role: 'assistant', id: `${id}-a`, content: 'Zo verdelen de studenten zich.', figures: [{ label: 'Studenten', json: JSON.stringify(figuur) }], done: true },
  ]
  const antwoord = await page.request.put(`/api/conversations/${id}`, { data: { title: titel, timestamp: Date.now(), messages } })
  expect(antwoord.ok(), `gesprek opslaan: ${antwoord.status()}`).toBe(true)
  return titel
}

// Wacht tot Plotly klaar is met tekenen en een resize (react-plotly roept er een bij het monteren aan, `responsive` bij
// elke maatwisseling) en de layout die Plotly houdt de hoogte nog heeft die de grafiek op het scherm heeft. Dan pas meten:
// de fout zat precies in wat er na zo'n resize overbleef.
async function meetGrafiek(page) {
  await page.waitForFunction(() => {
    const gd = document.querySelector('.chat-messages .js-plotly-plot')
    if (!gd?._fullLayout || gd._redrawTimer === undefined || gd._resolveResize) return false
    const hoogte = gd.getBoundingClientRect().height
    return gd.layout.height > 0 && Math.abs(gd.layout.height - hoogte) < 1 && gd.querySelectorAll('.ytick text').length > 0
  }, null, { timeout: 15_000 }).catch(() => {})
  return page.evaluate(() => {
    const gd = document.querySelector('.chat-messages .js-plotly-plot')
    const namen = [...gd.querySelectorAll('.ytick text')].map(t => t.getBoundingClientRect())
    let overlap = 0
    for (let i = 0; i < namen.length; i++) {
      for (let j = i + 1; j < namen.length; j++) {
        const a = namen[i]
        const b = namen[j]
        if (a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5 && a.left < b.right && b.left < a.right) overlap++
      }
    }
    return { hoogte: gd.getBoundingClientRect().height, stijl: gd.style.height, layoutHoogte: gd.layout.height ?? null, namen: namen.length, overlap }
  })
}

async function openLade(page) {
  await page.getByRole('button', { name: 'Gesprekken en suggesties' }).first().click()
  await expect(page.locator('.chat-sidebar.open')).toBeVisible()
}

async function viaLade(page, titel) {
  await openLade(page)
  await page.locator('.history-btn', { hasText: titel }).first().click()
  await expect(page.locator('.chat-messages .js-plotly-plot')).toHaveCount(1)
}

async function nieuwGesprek(page) {
  await openLade(page)
  await page.getByRole('button', { name: 'Nieuw gesprek' }).click()
  await expect(page.locator('.chat-messages .js-plotly-plot')).toHaveCount(0)
}

async function viaZoeken(page, titel) {
  await page.keyboard.press('Control+k')
  const palet = page.getByRole('dialog', { name: 'Zoeken' })
  await palet.getByRole('combobox', { name: 'Zoek in gesprekken en rapporten' }).fill(titel)
  await palet.getByRole('option', { name: titel }).first().click()
  await expect(page.locator('.chat-messages .js-plotly-plot')).toHaveCount(1)
}

async function viaGaVerder(page, titel) {
  await page.locator('.ga-verder-chip', { hasText: titel }).click()
  await expect(page.locator('.chat-messages .js-plotly-plot')).toHaveCount(1)
}

const goed = (m, n, wat) => {
  expect(m.namen, `${wat}: alle namen getekend`).toBe(n)
  expect(m.overlap, `${wat}: overlappende namen`).toBe(0)
  expect(m.hoogte, `${wat}: hoogte`).toBeGreaterThanOrEqual(n * 2 * NAMEN_RIJ)
  expect(m.layoutHoogte, `${wat}: gd.layout.height`).toBeCloseTo(m.hoogte, 0)
}

for (const [maat, apparaat] of Object.entries(APPARATEN)) {
  test.describe(`liggende staven op ${maat} (#1649)`, () => {
    test.use(apparaat)

    for (const n of [15, 18, 36]) {
      test(`${n} categorieën: lade, herladen, "Ga verder met" en Zoeken geven dezelfde hoogte`, async ({ page }) => {
        await page.goto('/chat')
        await handleLoginIfNeeded(page)
        const titel = await bewaarGesprek(page, liggend(n))
        await page.reload()

        await viaLade(page, titel)
        const lade = await meetGrafiek(page)
        goed(lade, n, 'lade')

        await page.reload()
        const herladen = await meetGrafiek(page)
        goed(herladen, n, 'herladen')
        expect(lade.hoogte, 'lade gelijk aan herladen').toBeCloseTo(herladen.hoogte, 0)

        await nieuwGesprek(page)
        await viaGaVerder(page, titel)
        const gaVerder = await meetGrafiek(page)
        goed(gaVerder, n, '"Ga verder met"')
        expect(gaVerder.hoogte, '"Ga verder met" gelijk aan herladen').toBeCloseTo(herladen.hoogte, 0)

        await nieuwGesprek(page)
        await viaZoeken(page, titel)
        const zoeken = await meetGrafiek(page)
        goed(zoeken, n, 'Zoeken')
        expect(zoeken.hoogte, 'Zoeken gelijk aan herladen').toBeCloseTo(herladen.hoogte, 0)
      })
    }
  })
}

// Vanaf 600 px breken de namen niet af en groeit de grafiek niet: de opgeslagen layout.height, of 340 zonder.
test.describe('liggende staven op 1280 px (#1649, geen regressie)', () => {
  test.use({ viewport: { width: 1280, height: 900 } })

  for (const [wat, layout, verwacht] of [['zonder eigen hoogte', {}, 340], ['met layout.height 620', { height: 620 }, 620]]) {
    test(`${wat}: ${verwacht} px, ook na herladen`, async ({ page }) => {
      await page.goto('/chat')
      await handleLoginIfNeeded(page)
      const titel = await bewaarGesprek(page, liggend(18, layout))
      await page.reload()
      await page.locator('.history-btn', { hasText: titel }).first().click()
      const grafiek = page.locator('.chat-messages .js-plotly-plot')
      await expect(grafiek.locator('.ytick text').first()).toBeVisible()
      await expect(grafiek).toHaveCSS('height', `${verwacht}px`)
      await page.reload()
      await expect(grafiek.locator('.ytick text').first()).toBeVisible()
      await expect(grafiek).toHaveCSS('height', `${verwacht}px`)
    })
  }
})
