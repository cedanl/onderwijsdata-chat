// De rapportvorm Kort (#997) past op hooguit 2 A4-pagina's: printmeting op de vaste casus van de persona-audit van
// 09-12-2026 (p6, vraag g2: instroom en marktaandeel van de Radboud Universiteit; dat rapport was 6 pagina's). De pdf komt
// uit hetzelfde printpad als "Opslaan als PDF": __edudataPrint.voorbereiden() in de rapport-HTML, dan Chromium page.pdf
// op A4 met de @page van het rapport. Zonder app: het rapport komt uit buildReportHtml (frontend/src/reportHtml.js), met
// esbuild gebundeld; Plotly uit frontend/node_modules. Draaien: npx playwright test --config=playwright.rapport.config.js
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { test, expect } from 'playwright/test'

const FRONTEND = fileURLToPath(new URL('../../frontend/', import.meta.url))
const vanFrontend = createRequire(`${FRONTEND}package.json`)
const PLOTLY = readFileSync(vanFrontend.resolve('plotly.js/dist/plotly.min.js'), 'utf8')
const PLOTLY_URL = '/plotly-rapport.min.js'
const CASUS = JSON.parse(readFileSync(new URL('./fixtures/rapport-p6-g2.json', import.meta.url), 'utf8'))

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
    bundle: true, write: false, format: 'esm', platform: 'node', plugins: [virtueel], logLevel: 'silent',
  })
  return import(`data:text/javascript;base64,${Buffer.from(uit.outputFiles[0].text).toString('base64')}`)
}

// De casus in een vorm: de onderdelen uit code zijn gelijk, de modeltekst volgt de lengteregel van de vorm.
function specIn(vorm) {
  const { conclusie, toelichtingen } = CASUS.tekst[vorm]
  return {
    ...CASUS.spec,
    vorm,
    conclusie,
    visualisaties: CASUS.spec.visualisaties.map((v, i) => ({ ...v, toelichting: toelichtingen[i] })),
    manifest: { ...CASUS.spec.manifest, vorm },
  }
}

let buildReportHtml

test.beforeAll(async () => {
  ({ buildReportHtml } = await laadRapportcode())
})

// Het rapport als pdf zoals "Opslaan als PDF" het maakt; geeft het aantal pagina's en de tekst van de kopjes.
async function afdruk(page, vorm) {
  const tag = `<script src="${PLOTLY_URL}"></script>`
  const html = buildReportHtml(specIn(vorm), { instelling: 'Radboud Universiteit Nijmegen' })
  expect(html).toContain(tag)
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.setContent(html.replace(tag, () => `<script>${PLOTLY}</script>`))
  await expect(page.locator('.js-plotly-plot')).toHaveCount(2)
  await page.locator('#rp1 .main-svg').first().waitFor()
  await page.evaluate(() => window.__edudataPrint.voorbereiden())
  await page.emulateMedia({ media: 'print', colorScheme: 'light' })
  const pdf = (await page.pdf({ format: 'A4', printBackground: true, preferCSSPageSize: true })).toString('latin1')
  // Het aantal pagina's staat in de paginaboom van de pdf: /Type /Pages … /Count n.
  const telling = [...pdf.matchAll(/\/Type\s*\/Pages\b[^>]*?\/Count\s+(\d+)/g)].map(m => Number(m[1]))
  expect(telling.length, 'paginaboom niet gevonden').toBeGreaterThan(0)
  const kopjes = await page.locator('.body h2.section-label').allTextContents()
  return { paginas: Math.max(...telling), kopjes }
}

test('Kort: de vaste casus is in de pdf hooguit 2 pagina\'s A4, met de conclusie vóór de figuren', async ({ page }) => {
  const { paginas, kopjes } = await afdruk(page, 'kort')

  expect(paginas).toBeLessThanOrEqual(2)
  expect(kopjes).toEqual(['Onderzoeksvraag', 'Conclusie', 'Visualisaties', 'Reikwijdte', 'Gekozen definities', 'Bronnen'])
  // De verantwoording staat er ook in Kort.
  await expect(page.locator('.manifest')).toContainText('rapportvorm kort')
})

test('Uitgebreid: dezelfde casus houdt de huidige inhoud en volgorde', async ({ page }) => {
  const { paginas, kopjes } = await afdruk(page, 'uitgebreid')

  expect(kopjes).toEqual(['Onderzoeksvraag', 'Reikwijdte', 'Gekozen definities', 'Visualisaties', 'Conclusie', 'Bronnen'])
  expect(paginas).toBeGreaterThan(2)
  await expect(page.locator('.def')).toHaveCount(CASUS.spec.definities.length)
})
