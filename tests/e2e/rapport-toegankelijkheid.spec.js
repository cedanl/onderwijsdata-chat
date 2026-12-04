// Het HTML-rapport in een echte browser: een grafiek is voor een schermlezer één afbeelding met een tekstalternatief
// (#1409), ook in een getagde PDF, en de tekst haalt in beide thema's het contrast van WCAG 2.2 AA (#1411).
// Zonder app: het rapport komt uit buildReportHtml (frontend/src/reportHtml.js), met esbuild gebundeld, en Plotly en
// axe-core komen uit frontend/node_modules. Draaien: npx playwright test --config=playwright.rapport.config.js
import { readFileSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { test, expect } from 'playwright/test'

const FRONTEND = fileURLToPath(new URL('../../frontend/', import.meta.url))
const vanFrontend = createRequire(`${FRONTEND}package.json`)
const PLOTLY = readFileSync(vanFrontend.resolve('plotly.js/dist/plotly.min.js'), 'utf8')
const AXE = readFileSync(vanFrontend.resolve('axe-core/axe.min.js'), 'utf8')
const PLOTLY_URL = '/plotly-rapport.min.js'

// De bundelaar zet `virtual:plotly-rapport` (een Vite-module) op een vaste URL; het rapport krijgt Plotly daarna inline.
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
    stdin: {
      contents: "export { buildReportHtml } from './reportHtml.js'\nexport { figuurBeschrijving } from './figuurBeschrijving.js'",
      resolveDir: `${FRONTEND}src`, loader: 'js',
    },
    bundle: true, write: false, format: 'esm', platform: 'node',
    plugins: [virtueel], logLevel: 'silent',
  })
  const code = uit.outputFiles[0].text
  return import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`)
}

const FIGUUR = {
  data: [
    { type: 'bar', name: 'Instroom', x: ['2021', '2022', '2023', '2024'], y: [1180, 1240, 1350, 1410] },
    { type: 'scatter', mode: 'lines+markers', name: 'Landelijk (index)', x: ['2021', '2022', '2023', '2024'], y: [1200, 1220, 1300, 1330] },
  ],
  layout: { title: { text: 'Instroom per jaar' }, xaxis: { title: { text: 'Jaar' } }, yaxis: { title: { text: 'Studenten' } } },
}

const SPEC = {
  title: 'Instroom ROC van Flevoland 2021–2024',
  onderzoeksvraag: 'Hoe ontwikkelt de eerstejaars instroom van ROC van Flevoland zich?',
  definities: [{ begrip: 'Eerstejaars', definitie: 'Student die voor het eerst staat ingeschreven bij een opleiding.' }],
  beantwoordt: ['De jaarlijkse ontwikkeling van de instroom'],
  beantwoordt_niet: ['De uitstroom naar de arbeidsmarkt'],
  visualisaties: [{
    titel: 'Instroom per jaar',
    toelichting: 'De instroom stijgt elk jaar.',
    figure_json: JSON.stringify(FIGUUR),
    bron: { bron: 'DUO', tekst: 'DUO · Instroom mbo', url: 'https://duo.nl/open_onderwijsdata/' },
  }],
  conclusie: 'De instroom steeg tussen 2021 en 2024 met **19%**.',
  bronnen: ['DUO: Instroom in het mbo'],
  auteur: 'gast',
  datum: '4 december 2026',
  manifest: { model: 'mock/default', app: '0.0.0' },
}

let rapport
let beschrijving

test.beforeAll(async () => {
  const { buildReportHtml, figuurBeschrijving } = await laadRapportcode()
  const html = buildReportHtml(SPEC, { instelling: 'ROC van Flevoland' })
  const tag = `<script src="${PLOTLY_URL}"></script>`
  expect(html).toContain(tag)
  rapport = html.replace(tag, () => `<script>${PLOTLY}</script>`)
  beschrijving = figuurBeschrijving(FIGUUR)
})

// Het thema zoals de viewer het zet (reportThema.js): een klasse op <html>, gelezen bij het tekenen.
async function open(page, thema) {
  const licht = thema === 'licht'
  await page.emulateMedia({ colorScheme: licht ? 'light' : 'dark' })
  await page.setContent(rapport.replace('<html lang="nl">', `<html lang="nl" class="${licht ? 'light' : 'dark'}">`))
  await page.locator('#rp0 .main-svg').first().waitFor()
}

test('een rapportgrafiek is één afbeelding met de beschrijving als naam', async ({ page }) => {
  await open(page, 'licht')
  const vis = page.locator('.vis').first()
  await expect(vis.getByRole('img', { name: beschrijving, exact: true })).toHaveCount(1)
  // De boom van de hele visualisatie: één img-knoop, geen eigen knopen voor de SVG's van Plotly.
  const boom = await vis.ariaSnapshot()
  const imgs = boom.split('\n').filter(r => /^\s*- '?img\b/.test(r))
  expect(imgs, boom).toHaveLength(1)
  expect(imgs[0]).toContain('Staafdiagram: Instroom per jaar')
})

for (const thema of ['licht', 'donker']) {
  test(`axe vindt geen contrastfouten in het ${thema}e thema`, async ({ page }) => {
    await open(page, thema)
    await page.addScriptTag({ content: AXE })
    const uitslag = await page.evaluate(() => window.axe.run(document, {
      runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa'] },
    }))
    const contrast = uitslag.violations.filter(v => v.id === 'color-contrast')
    expect(contrast.flatMap(v => v.nodes.map(n => `${n.target.join(' ')}: ${n.failureSummary}`))).toEqual([])
  })
}

test('een getagde PDF heeft geen figuur zonder tekstalternatief', async ({ page }, testInfo) => {
  await open(page, 'licht')
  await page.emulateMedia({ media: 'print', colorScheme: 'light' })
  const pdf = testInfo.outputPath('rapport.pdf')
  writeFileSync(pdf, await page.pdf({ format: 'A4', tagged: true, printBackground: true }))
  const script = `
import sys, pikepdf
pdf = pikepdf.open(sys.argv[1])
figuren, zonder = 0, 0
def loop(el):
    global figuren, zonder
    if isinstance(el, pikepdf.Array):
        for k in el: loop(k)
        return
    if not isinstance(el, pikepdf.Dictionary): return
    if el.get('/S') == '/Figure':
        figuren += 1
        if not str(el.get('/Alt', '')).strip(): zonder += 1
    if '/K' in el: loop(el.K)
loop(pdf.Root.StructTreeRoot)
print(figuren, zonder)
`
  const uit = spawnSync('uv', ['run', '--no-project', '--python', '3', '--with', 'pikepdf', 'python', '-I', '-c', script, pdf], {
    encoding: 'utf8',
  })
  expect(uit.status, uit.stderr).toBe(0)
  const [figuren, zonder] = uit.stdout.trim().split(' ').map(Number)
  expect(figuren).toBeGreaterThanOrEqual(1)
  expect(zonder).toBe(0)
})
