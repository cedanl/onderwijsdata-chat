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
// #1512, #1513, #1540: een grafiekkaart breekt niet tussen kop en grafiek, "Toon de waarden" staat niet op papier, en
// de afdruk is standaard kort (1-2 pagina's A4); "Volledig afdrukken" drukt het hele dashboard af. De pdf-tekst per
// pagina komt uit pypdf (via uv). Kop en grafiek op dezelfde pagina: elke grafiekkaart krijgt voor de
// afdruk een merkteken in zijn kop en een onder zijn grafiek, en beide staan op dezelfde pagina.
//
// De dashboardladingen zijn de fixtures van de vitest-tests (frontend/src/__tests__/fixtures/dashboards.json), zodat de
// meting niets van DUO nodig heeft. Met AFDRUK_LIVE=1 draaien daarnaast Mijn instelling, Landelijk en Arbeidsmarkt op
// de echte data van de app voor ROC Midden Nederland, Hogeschool Utrecht en Radboud Universiteit (de app moet de
// dashboards aan hebben, ENABLE_DASHBOARDS=true). Niet in CI. Draaien: `npx playwright test dashboard-afdrukken`
// (playwright.config.js), of tegen een app op een eigen poort: `E2E_BASE_URL=http://127.0.0.1:<poort> npx playwright
// test dashboard-afdrukken`.
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test, expect } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const DASHBOARDS = JSON.parse(readFileSync(new URL('../../frontend/src/__tests__/fixtures/dashboards.json', import.meta.url)))
const OPLEIDINGEN = JSON.parse(readFileSync(new URL('../../frontend/src/__tests__/fixtures/dashboardOpleidingen.json', import.meta.url)))
const INSTELLING = DASHBOARDS.regio.instelling
const STORAGE_ONBOARDED = 'openEDUdata_onboarded'
// A4 (210 mm) min twee marges van 10 mm, bij 96 dpi.
const PAGINA_MIN_MARGE = Math.floor(((210 - 2 * 10) / 25.4) * 96)
const A4 = { format: 'A4', margin: { top: '10mm', right: '10mm', bottom: '10mm', left: '10mm' } }
const AFDRUKREGEL = 'Korte afdruk: kerncijfers en trends. Alle onderdelen: kies Volledig afdrukken op het dashboard.'
// Per pagina de tekst van een pdf, als JSON, met pypdf (via uv, buiten het project: pypdf is geen afhankelijkheid).
const PDFTEKST = 'import json, sys\nfrom pypdf import PdfReader\njson.dump([p.extract_text() or "" for p in PdfReader(sys.argv[1]).pages], sys.stdout)'
const LIVE = ['ROC Midden Nederland', 'Hogeschool Utrecht', 'Radboud Universiteit']

// Een bron in het bronblok: de fixtures hebben er geen.
const metBron = (payload, bron = 'DUO') => ({ ...payload, bronnen: [{ bron, dataset: `${bron.toLowerCase()}-set`, titel: `Testbron ${bron}` }] })
// Een roc met de 16 mbo-sectoren (namen zoals bij ROC Midden Nederland, aantallen verzonnen): elke sector met
// onderdrukte diplomacellen, zodat de noot "Ten minste bij ..." zo lang is als op echte data.
const MBO_SECTOREN = [
  'Zorg en welzijn', 'Economie en administratie', 'Veiligheid en sport', 'Techniek en procesindustrie', 'Entree',
  'Mobiliteit en voertuigen', 'Bouw en infra', 'Informatie en communicatietechnologie', 'Uiterlijke verzorging',
  'Handel en ondernemerschap', 'Horeca en bakkerij', 'Afbouw, hout en onderhoud', 'Media en vormgeving',
  'Ambacht, laboratorium en gezondheidstechniek', 'Transport, scheepvaart en logistiek', 'Toerisme en recreatie',
]
const perSector = waarde => Object.fromEntries(MBO_SECTOREN.map((sector, i) => [sector, waarde(i)]))
const ARBEIDSMARKT_ROC = metBron({
  ...DASHBOARDS.arbeidsmarktmatch,
  type: 'mbo',
  gediplomeerden_per_sector: perSector(i => 1900 - i * 110),
  vacatures_per_sector: perSector(i => 7600 - i * 420),
  onderdrukt: { gediplomeerden_per_sector: perSector(i => 10 + i) },
  match_duiding: {
    drempel: 1.2, min_gediplomeerden: 30, diplomajaren: [2023, 2024, 2025], peildatum_ouderdom_maanden: 2, verouderd: false,
    vacatures: { periode: '2025 4e kwartaal t/m 2026 3e kwartaal', kwartalen: 4, voorlopig: true },
  },
}, 'CBS')
const LADINGEN = {
  regio: metBron(DASHBOARDS.regio),
  rendement: DASHBOARDS.rendement,
  nationaal: metBron(DASHBOARDS.nationaal),
  arbeidsmarktmatch: metBron(DASHBOARDS.arbeidsmarktmatch, 'CBS'),
  opleidingen: OPLEIDINGEN.hbo,
}

async function nabootsen(page, { ladingen = true } = {}) {
  // De dashboards staan lokaal standaard uit (ENABLE_DASHBOARDS); hun ladingen zijn hier toch nagebootst. Opleidingen
  // staat alleen aan met de Studiekeuzedatabase (`bronnen.studiekeuze`).
  await page.route(/\/api\/config(\?|$)/, async route => {
    const antwoord = await route.fetch()
    const config = await antwoord.json()
    route.fulfill({ response: antwoord, json: { ...config, dashboards_enabled: true, bronnen: { ...config.bronnen, studiekeuze: ladingen || config.bronnen?.studiekeuze } } })
  })
  if (ladingen) {
    await page.route(/\/api\/instellingen(\?|$)/, route => route.fulfill({ json: [{ naam: INSTELLING, type: 'hbo', aliassen: [] }] }))
    await page.route(/\/api\/dashboard\/[a-z_]+\?/, route => {
      const soort = new URL(route.request().url()).pathname.split('/').at(-1)
      return route.fulfill({ json: LADINGEN[soort] ?? { instelling: INSTELLING } })
    })
  }
  await page.addInitScript(sleutel => localStorage.setItem(sleutel, '1'), STORAGE_ONBOARDED)
}

// De knoppen drukken echt af; hier telt alleen dat ze het doen. `page.pdf` drukt daarna af, met de afdrukvorm die de
// knop zette, en vuurt zelf `beforeprint` en `afterprint`.
async function printNabootsen(page) {
  await page.addInitScript(() => {
    window.__geprint = 0
    window.print = () => { window.__geprint += 1 }
  })
}

async function openDashboard(page, id, instelling = INSTELLING) {
  await page.goto(`/dashboards?${new URLSearchParams({ id, instelling })}`)
  await handleLoginIfNeeded(page)
  await expect(page.locator('.dashboard-content .dashboard-sources')).toBeVisible({ timeout: 120_000 })
  // Ook de tweede ladingen (rendement, financiën, regio) zijn binnen.
  await expect(page.locator('.dashboard-content .db-skeleton-chart')).toHaveCount(0, { timeout: 120_000 })
  await expect(page.locator('.dashboard-content [aria-busy="true"]')).toHaveCount(0)
}

// Zonder witruimte en in kleine letters: pypdf zet spaties anders dan de pagina, en de titel van het bronblok staat in
// hoofdletters (text-transform).
const zonderWit = tekst => tekst.replace(/\s+/g, '').toLowerCase()

// Elke grafiekkaart (een kaart met een canvas) krijgt voor de afdruk een merkteken in zijn kop ("KOP<n>K"), een in de
// bovenrand van zijn eerste canvas ("BEGIN<n>B") en een in de onderrand van zijn laatste ("EIND<n>E"). Staan ze op dezelfde pagina, dan
// staat de kaart met kop en grafiek op één pagina, of Chromium het canvas nu als afbeelding of als vectoren in de pdf
// zet.
async function merkGrafiekkaarten(page) {
  return page.evaluate(() => {
    const kaarten = [...document.querySelectorAll('.dashboard-content .chart-card')]
      .filter(k => k.querySelector('canvas') && k.querySelector('.chart-title'))
    return kaarten.map((k, i) => {
      const n = String(i).padStart(2, '0')
      const kop = k.querySelector('.chart-title')
      const titel = kop.textContent
      kop.textContent = `KOP${n}K ${titel}`
      // Absoluut in de houder van het canvas, bovenaan en onderaan: zo staat het merkteken op de pagina waar het canvas
      // begint of eindigt, ook als de browser het canvas naar een volgende pagina schuift.
      const merk = (houder, tekst, kant) => {
        const el = document.createElement('div')
        el.className = 'test-merk'
        el.style.cssText = `position: absolute; left: 0; ${kant}: 0; font-size: 6px; line-height: 1;`
        el.textContent = tekst
        houder.style.position = 'relative'
        houder.appendChild(el)
      }
      const canvassen = k.querySelectorAll('canvas')
      merk(canvassen[0].parentElement, `BEGIN${n}B`, 'top')
      merk(canvassen[canvassen.length - 1].parentElement, `EIND${n}E`, 'bottom')
      return { kop: `KOP${n}K`, begin: `BEGIN${n}B`, eind: `EIND${n}E`, titel }
    })
  })
}

async function merkenWeg(page, kaarten) {
  await page.evaluate(kaarten => {
    for (const el of document.querySelectorAll('.dashboard-content .test-merk')) {
      el.parentElement.style.position = ''
      el.remove()
    }
    for (const kop of document.querySelectorAll('.dashboard-content .chart-title')) {
      for (const k of kaarten) kop.textContent = kop.textContent.replace(`${k.kop} `, '')
    }
  }, kaarten)
}

async function pdfPaginas(page) {
  const map = mkdtempSync(join(tmpdir(), 'dashboard-afdruk-'))
  const pad = join(map, 'afdruk.pdf')
  writeFileSync(pad, await page.pdf(A4))
  const uit = execFileSync('uv', ['run', '--no-project', '--python', '3', '--with', 'pypdf', 'python', '-c', PDFTEKST, pad], { encoding: 'utf8' })
  return JSON.parse(uit).map(tekst => ({ tekst }))
}

// Een afdruk: kort (de standaard, zoals Ctrl+P) of volledig (de knop). Geeft de pagina's, de gemerkte kaarten en de
// tekst terug.
async function afdruk(page, { volledig = false } = {}) {
  if (volledig) {
    await page.getByRole('button', { name: 'Volledig afdrukken' }).click()
    await expect(page.locator('.dashboard-content')).toHaveAttribute('data-afdruk', 'volledig')
  }
  const kaarten = await merkGrafiekkaarten(page)
  const paginas = await pdfPaginas(page)
  await merkenWeg(page, kaarten)
  // Na de afdruk is het scherm weer zoals het was: geen attribuut.
  await expect(page.locator('.dashboard-content')).not.toHaveAttribute('data-afdruk', /.*/)
  return { paginas, kaarten, tekst: paginas.map(p => p.tekst).join('\n') }
}

// #1512: elke grafiekkaart die op papier staat, begint zijn grafiek op de pagina van zijn kop; met `heel` (de kaarten
// zijn lager dan een pagina, zoals op Mijn instelling) staat ook het einde van de grafiek daar. Geeft de titels van de
// afgedrukte grafiekkaarten terug.
function verwachtKopBijGrafiek({ paginas, kaarten }, { heel = true } = {}) {
  const pagina = merk => paginas.findIndex(p => zonderWit(p.tekst).includes(merk.toLowerCase()))
  const afgedrukt = []
  for (const k of kaarten) {
    const [kop, begin, eind] = [pagina(k.kop), pagina(k.begin), pagina(k.eind)]
    if (kop < 0 && begin < 0 && eind < 0) continue
    expect(begin, `${k.titel}: kop op pagina ${kop + 1}, grafiek begint op pagina ${begin + 1}`).toBe(kop)
    if (heel) expect(eind, `${k.titel}: kop op pagina ${kop + 1}, einde van de grafiek op pagina ${eind + 1}`).toBe(kop)
    afgedrukt.push(k.titel)
  }
  return afgedrukt
}

function verwachtTekst(tekst, stukken) {
  for (const stuk of stukken) expect(zonderWit(tekst), stuk).toContain(zonderWit(stuk))
}

// Het bronblok staat onderaan: na elke kop van het dashboard.
function verwachtBronblokOnderaan(tekst, laatsteKop) {
  const plat = zonderWit(tekst)
  expect(plat.lastIndexOf('bronnen')).toBeGreaterThan(plat.indexOf(zonderWit(laatsteKop)))
}

const KERN_MIJN_INSTELLING = [
  'Afgedrukt op', AFDRUKREGEL, 'Kerncijfers', 'Ingeschrevenen per jaar', 'Eerstejaars instroom per jaar',
  'Marktaandeel over tijd', 'Gediplomeerden per jaar', 'Bronnen',
]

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

    // De volledige afdruk: daarin staan alle grafieken (#1540).
    await page.evaluate(() => { window.print = () => {} })
    await page.getByRole('button', { name: 'Volledig afdrukken' }).click()
    await page.pdf(A4)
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

// De maat van elk dashboardcanvas: de inline maat van Chart.js, de hoogte van de houder eromheen, de breedte van de
// tekening (de canvasbitmap in css-px: gelijk aan de inline breedte als Chart.js op die maat tekende, groter als het
// canvas als plaatje verkleind is) en de titel van de kaart.
function meetCanvassen() {
  return [...document.querySelectorAll('.dashboard-content .chart-card canvas')].map(c => ({
    breedte: parseFloat(c.style.width),
    hoogte: parseFloat(c.style.height),
    houder: c.parentElement.getBoundingClientRect().height,
    tekening: c.width / window.devicePixelRatio,
    titel: c.closest('.chart-card').querySelector('.chart-title')?.textContent ?? '',
  }))
}

// Arbeidsmarkt met de lading van een roc; elke afdruk legt bij `afterprint` de canvasmaten vast in `window.__afdruk`.
async function openArbeidsmarktRoc(page) {
  await page.addInitScript(`(${() => {
    window.__afdruk = []
    window.addEventListener('afterprint', () => { window.__afdruk.push(window.__meetCanvassen()) })
  }})()`)
  await page.addInitScript(`window.__meetCanvassen = ${meetCanvassen.toString()}`)
  await page.route(/\/api\/dashboard\/arbeidsmarktmatch\?/, route => route.fulfill({ json: ARBEIDSMARKT_ROC }))
  await openDashboard(page, '__builtin_arbeidsmarkt__')
}

const sectoren = papier => papier.find(c => c.titel.includes('Gediplomeerden en vacatures per sector'))

test.describe('kort en volledig afdrukken (#1512, #1513, #1540)', () => {
  test.use({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' })

  test.beforeEach(async ({ page }) => {
    await printNabootsen(page)
    await nabootsen(page)
  })

  test('Mijn instelling in printmedia: kaarten breken niet, geen "Toon de waarden", Ctrl+P geeft kort', async ({ page }) => {
    await openDashboard(page, '__builtin_mijn_instelling__')
    // Op het scherm: twee knoppen met een eigen naam, met het toetsenbord te bedienen; geen afdrukregel.
    const kort = page.getByRole('button', { name: 'Afdrukken (kort)' })
    const volledig = page.getByRole('button', { name: 'Volledig afdrukken' })
    await expect(kort).toBeVisible()
    await expect(volledig).toBeVisible()
    await expect(page.locator('.db-afdrukregel')).toBeHidden()
    await volledig.focus()
    await page.keyboard.press('Enter')
    expect(await page.evaluate(() => window.__geprint)).toBe(1)
    await expect(page.locator('.dashboard-content')).toHaveAttribute('data-afdruk', 'volledig')
    await page.evaluate(() => window.dispatchEvent(new Event('afterprint')))
    await expect(page.locator('.dashboard-content')).not.toHaveAttribute('data-afdruk', /.*/)
    await kort.focus()
    await page.keyboard.press('Space')
    expect(await page.evaluate(() => window.__geprint)).toBe(2)
    await expect(page.locator('.dashboard-content')).not.toHaveAttribute('data-afdruk', /.*/)

    // Ctrl+P: printmedia zonder knop.
    await page.emulateMedia({ media: 'print' })
    await expect(kort).toBeHidden()
    await expect(volledig).toBeHidden()
    await expect(page.locator('.db-afdrukregel')).toBeVisible()
    await expect(page.locator('.db-afdrukregel')).toHaveText(AFDRUKREGEL)
    const h2Kort = await page.locator('.dashboard-content h2:visible').allTextContents()
    expect(h2Kort).toEqual(['Kerncijfers', 'Trends'])
    const h3Kort = await page.locator('.dashboard-content h3:visible').allTextContents()
    expect(h3Kort).toEqual(['Ingeschrevenen per jaar', 'Eerstejaars instroom per jaar', 'Marktaandeel over tijd', 'Gediplomeerden per jaar'])
    await expect(page.locator('.dashboard-content .dashboard-sources')).toBeVisible()

    for (const vorm of ['kort', 'volledig']) {
      if (vorm === 'volledig') {
        await page.evaluate(() => document.querySelector('.dashboard-content').setAttribute('data-afdruk', 'volledig'))
        await expect(page.locator('.db-afdrukregel')).toBeHidden()
      }
      const stijlen = await page.evaluate(() => [...document.querySelectorAll('.dashboard-content .chart-card')].map(k => ({
        titel: k.querySelector('.chart-title')?.textContent,
        grafiek: Boolean(k.querySelector('canvas')),
        tabel: [...k.querySelectorAll('.tabel-scroll')].some(t => !t.closest('.waarden-details')),
        breken: getComputedStyle(k).breakInside,
      })))
      // #1512: een kaart met een grafiek breekt niet; alleen een kaart met een zichtbare datatabel mag dat.
      for (const s of stijlen) expect(s.breken, `${vorm}: ${s.titel}`).toBe(s.tabel ? 'auto' : 'avoid')
      expect(stijlen.filter(s => s.grafiek).length).toBeGreaterThan(5)
      expect(stijlen.some(s => s.tabel), 'de vergelijkingstabel').toBe(true)
      // #1513: geen "Toon de waarden" met een zichtbare hoogte.
      const hoogtes = await page.evaluate(() => [...document.querySelectorAll('.dashboard-content .waarden-details summary')]
        .map(s => s.getBoundingClientRect().height))
      expect(hoogtes.length).toBeGreaterThan(0)
      expect(hoogtes.every(h => h === 0), `${vorm}: ${hoogtes}`).toBe(true)
    }
    const h2Volledig = await page.locator('.dashboard-content h2:visible').allTextContents()
    expect(h2Volledig).toEqual(expect.arrayContaining(['Kerncijfers', 'Instroom en demografie', 'Diplomering', 'Sectoren']))
    // De kop "Trends" staat alleen in de korte afdruk.
    expect(h2Volledig).not.toContain('Trends')

    // Terug op het scherm: de waardentabel werkt als voorheen (#664).
    await page.evaluate(() => document.querySelector('.dashboard-content').removeAttribute('data-afdruk'))
    await page.emulateMedia({ media: 'screen' })
    const summary = page.locator('.dashboard-content .waarden-details summary').first()
    await expect(summary).toBeVisible()
    await summary.click()
    await expect(page.locator('.dashboard-content .waarden-details').first()).toHaveAttribute('open', '')
  })

  test('Mijn instelling: kort op hoogstens 2 pagina\'s A4, volledig met elke h2; kop en grafiek op één pagina', async ({ page }) => {
    await openDashboard(page, '__builtin_mijn_instelling__')
    const h2 = await page.locator('.dashboard-content h2:visible').allTextContents()

    const kort = await afdruk(page)
    expect(kort.paginas.length).toBeLessThanOrEqual(2)
    verwachtTekst(kort.tekst, [...KERN_MIJN_INSTELLING, INSTELLING])
    expect(zonderWit(kort.tekst)).not.toContain(zonderWit('Toon de waarden'))
    expect(zonderWit(kort.tekst)).not.toContain(zonderWit('Instellingen in de vergelijking'))
    verwachtBronblokOnderaan(kort.tekst, 'Gediplomeerden per jaar')
    expect(verwachtKopBijGrafiek(kort)).toEqual(['Ingeschrevenen per jaar', 'Eerstejaars instroom per jaar', 'Marktaandeel over tijd', 'Gediplomeerden per jaar'])

    const volledig = await afdruk(page, { volledig: true })
    expect(volledig.paginas.length).toBeGreaterThan(kort.paginas.length)
    verwachtTekst(volledig.tekst, [...h2, 'Afgedrukt op', 'Bronnen'])
    expect(zonderWit(volledig.tekst)).not.toContain(zonderWit(AFDRUKREGEL))
    expect(zonderWit(volledig.tekst)).not.toContain(zonderWit('Toon de waarden'))
    verwachtBronblokOnderaan(volledig.tekst, h2.at(-1))
    expect(verwachtKopBijGrafiek(volledig)).toHaveLength(volledig.kaarten.length)
    test.info().annotations.push({ type: 'pagina\'s', description: `Mijn instelling (fixture): kort ${kort.paginas.length}, volledig ${volledig.paginas.length}` })
  })

  const ANDERE = [
    { naam: 'Landelijk', id: '__builtin_nationaal__', kern: ['Positie per sector', 'Marktaandeel per sector'], laatste: 'Marktaandeel per sector' },
    { naam: 'Arbeidsmarkt', id: '__builtin_arbeidsmarkt__', kern: ['Gediplomeerden en vacatures per sector'], laatste: 'Gediplomeerden en vacatures per sector' },
    { naam: 'Opleidingen', id: '__builtin_opleidingen__', kern: ['Overzicht', 'Met numerus fixus'], laatste: 'Met numerus fixus', alleenVolledig: ['Numerus fixus en decentrale selectie'] },
  ]
  for (const { naam, id, kern, laatste, alleenVolledig = [] } of ANDERE) {
    test(`${naam}: kort op hoogstens 2 pagina's A4, volledig met elke h2`, async ({ page }) => {
      await openDashboard(page, id)
      const h2 = await page.locator('.dashboard-content h2:visible').allTextContents()
      const kort = await afdruk(page)
      expect(kort.paginas.length).toBeLessThanOrEqual(2)
      verwachtTekst(kort.tekst, ['Afgedrukt op', AFDRUKREGEL, ...kern, 'Bronnen'])
      for (const stuk of alleenVolledig) expect(zonderWit(kort.tekst)).not.toContain(zonderWit(stuk))
      verwachtBronblokOnderaan(kort.tekst, laatste)
      verwachtKopBijGrafiek(kort)

      const volledig = await afdruk(page, { volledig: true })
      verwachtTekst(volledig.tekst, [...h2, ...alleenVolledig, 'Bronnen'])
      expect(zonderWit(volledig.tekst)).not.toContain(zonderWit(AFDRUKREGEL))
      verwachtBronblokOnderaan(volledig.tekst, h2.at(-1))
      // Een grafiek hoger dan een pagina (de vacatures per bedrijfstak) breekt onvermijdelijk; zijn kop gaat mee.
      verwachtKopBijGrafiek(volledig, { heel: false })
      test.info().annotations.push({ type: 'pagina\'s', description: `${naam} (fixture): kort ${kort.paginas.length}, volledig ${volledig.paginas.length}` })
    })
  }

  // Een roc heeft 16 mbo-sectoren; op het scherm breekt "Ambacht, laboratorium en gezondheidstechniek" over vier
  // regels, dus de grafiek gediplomeerden en vacatures is 1276 px hoog. Op echte data (ROC Midden Nederland) schoof die
  // kaart naar pagina 2 en het bronblok naar pagina 3. Op papier staan de namen op één regel en is de grafiek lager.
  test('Arbeidsmarkt van een roc (16 sectoren): kort op hoogstens 2 pagina\'s, de letters van de grafiek op ware grootte', async ({ page }) => {
    await openArbeidsmarktRoc(page)
    const scherm = await page.evaluate(() => window.__meetCanvassen())
    expect(Math.max(...scherm.map(c => c.hoogte)), 'de grafiek met 16 sectoren op het scherm').toBeGreaterThan(1200)

    const kort = await afdruk(page)
    expect(kort.paginas.length).toBeLessThanOrEqual(2)
    verwachtTekst(kort.tekst, ['Afgedrukt op', AFDRUKREGEL, 'Gediplomeerden en vacatures per sector', 'Ten minste bij', 'Bronnen'])
    verwachtBronblokOnderaan(kort.tekst, 'Gediplomeerden en vacatures per sector')
    verwachtKopBijGrafiek(kort)
    // Op papier: de grafiek is hoogstens 440 px, vult zijn houder en is opnieuw getekend (canvas zo breed als zijn
    // tekening), niet als plaatje verkleind: de letters houden hun schermgrootte.
    const papierKort = sectoren((await page.evaluate(() => window.__afdruk))[0])
    expect(papierKort.hoogte).toBeLessThanOrEqual(440)
    expect(papierKort.houder - papierKort.hoogte).toBeLessThanOrEqual(1)
    expect(Math.abs(papierKort.tekening - papierKort.breedte)).toBeLessThanOrEqual(1)

    // Volledig: dezelfde grafiek opnieuw getekend op hoogstens 780 px, ook op ware grootte.
    const volledig = await afdruk(page, { volledig: true })
    verwachtTekst(volledig.tekst, ['Gediplomeerden en vacatures per sector', 'Bronnen'])
    verwachtKopBijGrafiek(volledig, { heel: false })
    const papierVolledig = sectoren((await page.evaluate(() => window.__afdruk))[1])
    expect(papierVolledig.hoogte).toBeLessThanOrEqual(780)
    expect(Math.abs(papierVolledig.tekening - papierVolledig.breedte)).toBeLessThanOrEqual(1)
    // Daarna weer de schermmaat.
    await expect.poll(() => page.evaluate(() => window.__meetCanvassen().map(c => [c.breedte, c.hoogte])))
      .toEqual(scherm.map(c => [c.breedte, c.hoogte]))
    test.info().annotations.push({ type: 'pagina\'s', description: `Arbeidsmarkt roc (fixture): kort ${kort.paginas.length}, volledig ${volledig.paginas.length}` })
  })

  // Een grafiek die nog beweegt (de opbouw na het laden duurt 1 s), zette Chart.js pas bij het volgende beeld op zijn
  // nieuwe maat; dat beeld kwam niet vóór de afdruk, dus het schermcanvas stond uitgerekt in zijn nieuwe kader.
  test.describe('met beweging aan', () => {
    test.use({ reducedMotion: 'no-preference' })

    test('Arbeidsmarkt van een roc, meteen na het laden afgedrukt: de grafiek is opnieuw getekend', async ({ page }) => {
      await openArbeidsmarktRoc(page)
      const kort = await afdruk(page)
      expect(kort.paginas.length).toBeLessThanOrEqual(2)
      const papier = sectoren((await page.evaluate(() => window.__afdruk))[0])
      expect(papier.hoogte).toBeLessThanOrEqual(440)
      expect(Math.abs(papier.tekening - papier.breedte), `canvas ${papier.breedte} px breed, tekening ${papier.tekening} px`).toBeLessThanOrEqual(1)
    })
  })
})

// Op de echte data van de app (AFDRUK_LIVE=1): de drie instellingen van #1540.
test.describe('kort en volledig op echte data (#1540)', () => {
  test.skip(!process.env.AFDRUK_LIVE, 'alleen met AFDRUK_LIVE=1 (echte DUO-, CBS- en ROA-data)')
  test.use({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' })
  test.setTimeout(300_000)

  test.beforeEach(async ({ page }) => {
    await printNabootsen(page)
    await nabootsen(page, { ladingen: false })
  })

  for (const instelling of LIVE) {
    test(`Mijn instelling, ${instelling}`, async ({ page }) => {
      await openDashboard(page, '__builtin_mijn_instelling__', instelling)
      const h2 = await page.locator('.dashboard-content h2:visible').allTextContents()
      const ondergrens = await page.locator('.dashboard-content [data-afdruk-kort] .dashboard-noot:has-text("ondergrens")').allTextContents()
      const tenMinste = await page.locator('.dashboard-content [data-afdruk-kort] .kpi-ondergrens').count()
      const kort = await afdruk(page)
      expect(kort.paginas.length).toBeLessThanOrEqual(2)
      verwachtTekst(kort.tekst, [...KERN_MIJN_INSTELLING, instelling])
      // Een voorbehoud bij een kort blok gaat mee.
      verwachtTekst(kort.tekst, ondergrens)
      if (tenMinste) expect(zonderWit(kort.tekst)).toContain('tenminste')
      verwachtBronblokOnderaan(kort.tekst, 'Gediplomeerden per jaar')
      verwachtKopBijGrafiek(kort)

      const volledig = await afdruk(page, { volledig: true })
      verwachtTekst(volledig.tekst, [...h2, 'Bronnen'])
      expect(zonderWit(volledig.tekst)).not.toContain(zonderWit(AFDRUKREGEL))
      verwachtBronblokOnderaan(volledig.tekst, h2.at(-1))
      // Een kaart hoger dan een pagina (de marktpositie van een grote hogeschool) breekt; zijn kop gaat mee.
      verwachtKopBijGrafiek(volledig, { heel: false })
      test.info().annotations.push({ type: 'pagina\'s', description: `Mijn instelling, ${instelling}: kort ${kort.paginas.length}, volledig ${volledig.paginas.length}` })
    })

    for (const [naam, id, kern] of [
      ['Landelijk', '__builtin_nationaal__', ['Positie per', 'Marktaandeel per']],
      ['Arbeidsmarkt', '__builtin_arbeidsmarkt__', ['Gediplomeerden en vacatures per sector']],
    ]) {
      test(`${naam}, ${instelling}`, async ({ page }) => {
        await openDashboard(page, id, instelling)
        const kort = await afdruk(page)
        expect(kort.paginas.length).toBeLessThanOrEqual(2)
        verwachtTekst(kort.tekst, ['Afgedrukt op', AFDRUKREGEL, ...kern, 'Bronnen'])
        verwachtKopBijGrafiek(kort)
        test.info().annotations.push({ type: 'pagina\'s', description: `${naam}, ${instelling}: kort ${kort.paginas.length}` })
      })
    }
  }
})
