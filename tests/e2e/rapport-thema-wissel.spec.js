// Het rapportvenster in modus "Systeem" volgt een wissel van de OS-voorkeur, ook in de grafieken (#1685), gemeten in
// Chromium met de echte Plotly. Zonder klasse op <html> tekent het figuurscript (reportHtml.js) elke grafiek opnieuw
// bij een `change` van prefers-color-scheme; met de klasse light of dark (modi "Licht" en "Donker") blijft hij staan.
// Na de wissel gelden de aanpassingen van de smalle weergave nog: afgebroken namen, gegroeide hoogte (_ng), geen
// sleepzoom en role="none" op wat Plotly tekent (_pr).
// Zonder app: de code komt uit frontend/src, met esbuild gebundeld; Plotly uit frontend/node_modules.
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

async function laadRapportcode() {
  const { build } = vanFrontend('esbuild')
  const virtueel = {
    name: 'plotly-rapport',
    setup(b) {
      b.onResolve({ filter: /^virtual:plotly-rapport$/ }, () => ({ path: 'v', namespace: 'v' }))
      b.onLoad({ filter: /.*/, namespace: 'v' }, () => ({ contents: `export default ${JSON.stringify(PLOTLY_URL)}`, loader: 'js' }))
    },
  }
  const uit = await build({
    stdin: { contents: "export { buildReportHtml } from './reportHtml.js'", resolveDir: `${FRONTEND}src`, loader: 'js' },
    bundle: true, write: false, format: 'esm', platform: 'node', minify: true,
    plugins: [virtueel], logLevel: 'silent',
  })
  return import(`data:text/javascript;base64,${Buffer.from(uit.outputFiles[0].text).toString('base64')}`)
}

// Een zwarte staaf: in het donker wordt die licht (_dd); terug naar licht moet hij weer zwart zijn, anders is de al
// omgezette data opnieuw gebruikt.
const FIGUUR = {
  data: [{ type: 'bar', name: 'Instroom', x: ['2021', '2022', '2023', '2024'], y: [1180, 1240, 1350, 1410], marker: { color: '#000000' } }],
  layout: { title: { text: 'Instroom per jaar' }, xaxis: { title: { text: 'Jaar' } }, yaxis: { title: { text: 'Studenten' } } },
}
const LICHT = { plot: '#F9FAFB', font: '#374151', staaf: '#000000' }
const DONKER = { plot: '#111827', font: '#D1D5DB', staaf: '#F9FAFB' }

const spec = figuur => ({
  title: 'Instroom', onderzoeksvraag: 'Hoe ontwikkelt de instroom zich?', definities: [], beantwoordt: [], beantwoordt_niet: [],
  visualisaties: [{ titel: 'Instroom per jaar', toelichting: '', figure_json: JSON.stringify(figuur), bron: null }],
  conclusie: '', bronnen: [], auteur: 'gast', datum: '14 december 2026', manifest: {},
})

let buildReportHtml
test.beforeAll(async () => {
  ({ buildReportHtml } = await laadRapportcode())
})

function rapport(figuur, klasse) {
  const html = buildReportHtml(spec(figuur))
  const tag = `<script src="${PLOTLY_URL}"></script>`
  expect(html).toContain(tag)
  const metPlotly = html.replace(tag, () => `<script>${PLOTLY}</script>`)
  return klasse ? metPlotly.replace('<html lang="nl">', `<html lang="nl" class="${klasse}">`) : metPlotly
}

async function open(page, html, os) {
  await page.emulateMedia({ colorScheme: os })
  await page.setContent(html)
  await page.locator('#rp0 .main-svg').first().waitFor()
}

// De kleuren zoals Plotly ze getekend heeft.
const kleuren = page => page.evaluate(() => {
  const e = document.getElementById('rp0')
  return { plot: e._fullLayout.plot_bgcolor, font: e._fullLayout.font.color, staaf: e._fullData[0].marker.color }
})

// Binnen 1 s na de wissel (criterium van #1685); expect.poll wacht op de toestand, niet op de klok.
const binnenEenSeconde = { timeout: 1000, intervals: [50] }

test('modus Systeem: de grafiek volgt een OS-wissel licht -> donker -> licht zonder herladen', async ({ page }) => {
  await open(page, rapport(FIGUUR), 'light')
  expect(await kleuren(page)).toEqual(LICHT)
  await page.evaluate(() => { window.__zelfdePagina = true })

  await page.emulateMedia({ colorScheme: 'dark' })
  await expect.poll(() => kleuren(page), binnenEenSeconde).toEqual(DONKER)

  await page.emulateMedia({ colorScheme: 'light' })
  await expect.poll(() => kleuren(page), binnenEenSeconde).toEqual(LICHT)
  expect(await page.evaluate(() => window.__zelfdePagina)).toBe(true)
})

test('modus Systeem: ook donker -> licht als het rapport donker opende', async ({ page }) => {
  await open(page, rapport(FIGUUR), 'dark')
  expect(await kleuren(page)).toEqual(DONKER)
  await page.emulateMedia({ colorScheme: 'light' })
  await expect.poll(() => kleuren(page), binnenEenSeconde).toEqual(LICHT)
})

for (const [klasse, verwacht, os] of [['light', LICHT, ['light', 'dark']], ['dark', DONKER, ['dark', 'light']]]) {
  test(`modus ${klasse === 'light' ? 'Licht' : 'Donker'}: een OS-wissel verandert de grafiek niet`, async ({ page }) => {
    await open(page, rapport(FIGUUR, klasse), os[0])
    expect(await kleuren(page)).toEqual(verwacht)
    await page.evaluate(() => {
      window.__getekend = 0
      document.getElementById('rp0').on('plotly_afterplot', () => { window.__getekend += 1 })
    })
    await page.emulateMedia({ colorScheme: os[1] })
    // Een gebeurtenis die wel zou tekenen, doet dat binnen een paar frames; een seconde is ruim.
    await page.waitForTimeout(1000) // bewust een vaste tijd: hier wordt het uitblijven van een tekenbeurt gemeten
    expect(await page.evaluate(() => window.__getekend)).toBe(0)
    expect(await kleuren(page)).toEqual(verwacht)
  })
}

test('smalle weergave: na een wissel gelden afgebroken namen, hoogte, geen sleepzoom en role="none" nog', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await open(page, rapport(STAVEN), 'light')
  const stand = () => page.evaluate(() => {
    const e = document.getElementById('rp0')
    const l = e._fullLayout
    return {
      plot: l.plot_bgcolor,
      hoogte: e.style.height,
      plotvlak: l._size.h,
      dragmode: l.dragmode,
      afgebroken: (l.yaxis.ticktext || []).some(t => String(t).includes('<br>')),
      zonderRol: Array.prototype.filter.call(e.querySelectorAll('*'), n => n.getAttribute('role') !== 'none').length,
    }
  })
  // _ng laat de figuur groeien na de eerste tekenbeurt; wacht tot die hoogte staat.
  await expect.poll(async () => (await stand()).hoogte, { timeout: 5000 }).not.toBe('')
  const voor = await stand()
  expect(voor).toMatchObject({ plot: LICHT.plot, dragmode: false, afgebroken: true, zonderRol: 0 })

  await page.emulateMedia({ colorScheme: 'dark' })
  await expect.poll(async () => (await stand()).plot, binnenEenSeconde).toBe(DONKER.plot)
  const na = await stand()
  expect(na).toMatchObject({ dragmode: false, afgebroken: true, zonderRol: 0, hoogte: voor.hoogte })
  expect(na.plotvlak).toBeGreaterThanOrEqual(voor.plotvlak - 1)
})
