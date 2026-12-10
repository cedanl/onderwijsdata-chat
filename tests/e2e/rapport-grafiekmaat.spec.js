// Grafieken passen in hun kader (bundel #1549), gemeten in Chromium met de echte Plotly:
// - #1503: een lange titel breekt af in het rapport op 1400 px, na voorbereiden() voor afdrukken en in de Word-afbeelding;
// - #1505: na voorbereiden() en printmedia is elke grafiek hoogstens zo breed als haar .plot-img; herstellen() zet hem terug;
// - #1504: bij twee lijnen met waardelabels gaan de labels weg in rapport en Word, bij één lijn blijven ze;
// - #1516: in de chat op 390 px blijven de namen van liggende staven binnen de grafiek, met minstens 140 px plotvlak.
// Zonder app: de code komt uit frontend/src, met esbuild gebundeld en geminificeerd zoals in de build (de functies die het
// rapport als tekst overneemt, figuurAfbreken.js, moeten dat overleven). Plotly komt uit frontend/node_modules.
// Draaien: npx playwright test --config=playwright.rapport.config.js
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { test, expect } from 'playwright/test'

const FRONTEND = fileURLToPath(new URL('../../frontend/', import.meta.url))
const vanFrontend = createRequire(`${FRONTEND}package.json`)
const PLOTLY = readFileSync(vanFrontend.resolve('plotly.js/dist/plotly.min.js'), 'utf8')
const PLOTLY_URL = '/plotly-rapport.min.js'
const STAVEN = JSON.parse(readFileSync(`${FRONTEND}src/__tests__/fixtures/liggendeStavenTelefoon.json`, 'utf8'))

async function laadCode() {
  const { build } = vanFrontend('esbuild')
  const virtueel = {
    name: 'plotly-rapport',
    setup(b) {
      b.onResolve({ filter: /^virtual:plotly-rapport$/ }, () => ({ path: 'v', namespace: 'v' }))
      b.onLoad({ filter: /.*/, namespace: 'v' }, () => ({ contents: `export default ${JSON.stringify(PLOTLY_URL)}`, loader: 'js' }))
    },
  }
  const uit = await build({
    stdin: {
      contents: [
        "export { buildReportHtml, PRINT_BREEDTE } from './reportHtml.js'",
        "export { metGrafiekVraag, GRAFIEK_VRAAG } from './rapportGrafieken.js'",
        "export { FRAME_BRON } from './reportFrame.js'",
        "export { chatFigureData, chatFigureLayout, figureHeight } from './figureLayout.js'",
      ].join('\n'),
      resolveDir: `${FRONTEND}src`, loader: 'js',
    },
    bundle: true, write: false, format: 'esm', platform: 'node', minify: true,
    plugins: [virtueel], logLevel: 'silent',
  })
  return import(`data:text/javascript;base64,${Buffer.from(uit.outputFiles[0].text).toString('base64')}`)
}

// De titel uit #1503 (133 tekens), en een kop die iets anders zegt: dan blijft de figuurtitel staan.
const LANGE_TITEL = 'Landelijk: mbo-studenten zonder diploma die een jaar later niet meer in het onderwijs staan (% van alle mbo-studenten in het basisjaar)'
const JAREN = ["2019/'20", "2020/'21", "2021/'22", "2022/'23", "2023/'24", "2024/'25"]
const lijn = (name, y, mode = 'lines+markers+text') => ({
  type: 'scatter', mode, name, x: JAREN, y, text: y.map(v => String(v).replace('.', ',')), textposition: 'top center',
})
const TWEE_LIJNEN = {
  data: [lijn('ROC Midden Nederland', [9.1, 9.8, 9.2, 8.8, 8.7, 8.6]), lijn('Landelijk', [8.4, 8.9, 8.6, 8.3, 8.0, 8.1])],
  layout: { title: { text: LANGE_TITEL, font: { size: 16, color: '#222' } }, xaxis: { type: 'category' }, yaxis: { title: { text: '%' } } },
}
const EEN_LIJN = { data: [lijn('Landelijk', [8.4, 8.9, 8.6, 8.3, 8.0, 8.1])], layout: { title: { text: 'Kort' } } }
const vis = (titel, figuur) => ({ titel, toelichting: '', figure_json: JSON.stringify(figuur), bron: null })
const spec = visualisaties => ({
  title: 'Voortijdig schoolverlaten', onderzoeksvraag: 'Hoeveel mbo-studenten stoppen zonder diploma?', definities: [],
  beantwoordt: [], beantwoordt_niet: [], visualisaties, conclusie: '', bronnen: [], auteur: 'gast', datum: '10 december 2026', manifest: {},
})

let code
test.beforeAll(async () => {
  code = await laadCode()
})

function rapport(visualisaties) {
  const html = code.metGrafiekVraag(code.buildReportHtml(spec(visualisaties)))
  const tag = `<script src="${PLOTLY_URL}"></script>`
  expect(html).toContain(tag)
  return html.replace(tag, () => `<script>${PLOTLY}</script>`)
}

async function open(page, visualisaties, width = 1400) {
  await page.setViewportSize({ width, height: 900 })
  await page.setContent(rapport(visualisaties).replace('<html lang="nl">', '<html lang="nl" class="light">'))
  for (let i = 0; i < visualisaties.length; i++) await page.locator(`#rp${i} .main-svg`).first().waitFor()
}

// Per grafiek: de svg, haar .plot-img en de titeltekst (alle regels samen), in px van het venster.
const maten = page => page.evaluate(() => Array.from(document.querySelectorAll('.js-plotly-plot')).map(e => {
  const svg = e.querySelector('svg.main-svg').getBoundingClientRect()
  const titel = e.querySelector('.gtitle')
  const t = titel && titel.getBoundingClientRect()
  return {
    svg: { left: svg.left, right: svg.right, width: svg.width },
    kader: e.closest('.plot-img').getBoundingClientRect().width,
    titel: t && { left: t.left, right: t.right, top: t.top, bottom: t.bottom, regels: titel.querySelectorAll('tspan.line').length || 1 },
    titelTekst: titel && titel.textContent,
    svgTop: svg.top,
  }
}))

const binnen = (m, wat) => {
  expect(m.titel, `${wat}: titel`).toBeTruthy()
  expect(m.titel.left, `${wat}: titel links`).toBeGreaterThanOrEqual(m.svg.left)
  expect(m.titel.right, `${wat}: titel rechts`).toBeLessThanOrEqual(m.svg.right)
  expect(m.titel.top, `${wat}: titel boven`).toBeGreaterThanOrEqual(m.svgTop)
}

// Plotly tekent na een relayout async: wacht (met een grens) tot de svg van elke grafiek de breedte heeft die `doel` geeft,
// in px of als functie van de breedte van het scherm ervoor.
const wachtOpBreedte = (page, doel) => page.waitForFunction(
  d => Array.from(document.querySelectorAll('.js-plotly-plot')).every((e, i) => {
    const w = e.querySelector('svg.main-svg').getBoundingClientRect().width
    return Array.isArray(d) ? Math.abs(w - d[i]) < 1 : w <= d
  }),
  doel, { timeout: 10_000 },
)

test('#1503: een lange titel breekt af op het scherm (1400 px) en past in de svg', async ({ page }) => {
  await open(page, [vis('Zonder diploma, landelijk', TWEE_LIJNEN)])
  const [m] = await maten(page)
  expect(m.titel.regels).toBeGreaterThan(1)
  binnen(m, 'scherm')
  // Geen teken weg: de regels samen zijn de hele titel.
  expect(m.titelTekst.replace(/\s+/g, '')).toBe(LANGE_TITEL.replace(/\s+/g, ''))
})

test('#1503/#1505: na voorbereiden() past elke grafiek met titel in haar kader, en herstellen() zet het scherm terug', async ({ page }) => {
  await open(page, [vis('Zonder diploma, landelijk', TWEE_LIJNEN), vis('Eén lijn', EEN_LIJN)])
  const voor = await maten(page)
  await page.evaluate(() => window.__edudataPrint.voorbereiden())
  await wachtOpBreedte(page, code.PRINT_BREEDTE)
  await page.emulateMedia({ media: 'print' })
  const print = await maten(page)
  expect(print).toHaveLength(2)
  for (const [i, m] of print.entries()) {
    expect(m.svg.width, `grafiek ${i}: svg niet breder dan .plot-img`).toBeLessThanOrEqual(m.kader)
    // Het kader wordt gevuld: niet meer dan een paar pixels speling.
    expect(m.svg.width, `grafiek ${i}: svg vult .plot-img`).toBeGreaterThanOrEqual(m.kader - 4)
  }
  binnen(print[0], 'print')
  expect(print[0].titel.regels).toBeGreaterThan(voor[0].titel.regels)

  await page.emulateMedia({ media: 'screen' })
  await page.evaluate(() => window.__edudataPrint.herstellen())
  const breedte = voor.map(m => m.svg.width)
  await wachtOpBreedte(page, breedte)
  const na = await maten(page)
  expect(na.map(m => m.svg.width)).toEqual(breedte)
  expect(na[0].titel.regels).toBe(voor[0].titel.regels)
  binnen(na[0], 'na herstellen')
})

// Het script van rapportGrafieken.js maakt de Word-PNG's; hier wordt vastgelegd wat het aan Plotly.toImage geeft.
async function wordFiguren(page) {
  return page.evaluate(({ bron, vraag }) => new Promise(resolve => {
    const gezien = []
    const echt = window.Plotly.toImage
    window.Plotly.toImage = (gd, opties) => {
      gezien.push({ data: JSON.parse(JSON.stringify(gd.data)), layout: JSON.parse(JSON.stringify(gd.layout)), opties })
      return echt(gd, opties)
    }
    window.addEventListener('message', ev => {
      if (ev.data && ev.data.grafieken) resolve({ gezien, grafieken: ev.data.grafieken.map(g => typeof g === 'string' && g.startsWith('data:image/png')) })
    })
    window.postMessage({ bron, vraag, id: 'test' }, '*')
  }), { bron: code.FRAME_BRON, vraag: code.GRAFIEK_VRAAG })
}

test('#1503/#1504: de Word-afbeelding krijgt een titel die op 680 px past en geen botsende waardelabels', async ({ page }) => {
  await open(page, [vis('Zonder diploma, landelijk', TWEE_LIJNEN), vis('Eén lijn', EEN_LIJN)])
  const { gezien, grafieken } = await wordFiguren(page)
  expect(grafieken).toEqual([true, true])
  expect(gezien[0].opties.width).toBe(code.PRINT_BREEDTE)
  // Twee lijnen: geen tekst in de mode, wel de waarden in text (hover). Eén lijn: labels blijven.
  for (const t of gezien[0].data) {
    expect(t.mode.split('+')).not.toContain('text')
    expect(t.text).toHaveLength(JAREN.length)
  }
  expect(gezien[1].data[0].mode).toBe('lines+markers+text')
  // De layout die naar toImage ging, opnieuw getekend op de breedte van de afbeelding.
  const m = await page.evaluate(async ({ data, layout, opties }) => {
    const div = document.createElement('div')
    document.body.prepend(div)
    await window.Plotly.newPlot(div, data, { ...layout, width: opties.width, height: opties.height })
    const svg = div.querySelector('svg.main-svg').getBoundingClientRect()
    const t = div.querySelector('.gtitle').getBoundingClientRect()
    return { svg: { left: svg.left, right: svg.right }, svgTop: svg.top, titel: { left: t.left, right: t.right, top: t.top, regels: div.querySelectorAll('.gtitle tspan.line').length } }
  }, gezien[0])
  expect(m.titel.regels).toBeGreaterThan(1)
  binnen(m, 'Word')
})

test('#1504: in het rapport tekent een grafiek met twee lijnen geen waardelabels, met één lijn wel', async ({ page }) => {
  await open(page, [vis('Twee lijnen', TWEE_LIJNEN), vis('Eén lijn', EEN_LIJN)])
  const labels = await page.evaluate(() => Array.from(document.querySelectorAll('.js-plotly-plot')).map(e => e.querySelectorAll('.textpoint').length))
  expect(labels).toEqual([0, JAREN.length])
})

test('#1516: in de chat op 390 px blijven de namen van liggende staven binnen de grafiek, met minstens 140 px plotvlak', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  // De grafiek in de chat is op een telefoon van 390 px 318 px breed (gemeten in #1516).
  const breedte = 318
  const layout = code.chatFigureLayout(STAVEN, false, breedte)
  const data = code.chatFigureData(STAVEN, breedte)
  const hoogte = code.figureHeight(layout, 340)
  await page.setContent(`<!doctype html><html><head><script>${PLOTLY}</script></head><body style="margin:0">`
    + `<div id="chat" style="margin-left:36px;width:${breedte}px;height:${hoogte}px"></div></body></html>`)
  const m = await page.evaluate(async ({ data, layout }) => {
    const div = document.getElementById('chat')
    await window.Plotly.newPlot(div, data, layout, { responsive: true, displayModeBar: false })
    const svg = div.querySelector('svg.main-svg').getBoundingClientRect()
    return {
      svgLeft: svg.left,
      links: Array.from(div.querySelectorAll('.ytick text')).map(t => t.getBoundingClientRect().left),
      plotvlak: div.querySelector('.nsewdrag').getBoundingClientRect().width,
    }
  }, { data, layout })
  expect(m.links.length).toBe(STAVEN.data[0].y.length)
  for (const l of m.links) {
    expect(l).toBeGreaterThanOrEqual(0)
    expect(l).toBeGreaterThanOrEqual(m.svgLeft)
  }
  expect(m.plotvlak).toBeGreaterThanOrEqual(140)
})
