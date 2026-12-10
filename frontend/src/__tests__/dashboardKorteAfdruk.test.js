// @vitest-environment jsdom
// #1540 (besluit K10c): een afgedrukt dashboard is standaard kort, de kerncijfers en trends op 1-2 pagina's A4; de
// volledige afdruk gaat via een tweede knop. Kort is de standaard van de print-CSS (ook Ctrl+P): alleen de blokken met
// `data-afdruk-kort` komen op papier. "Volledig afdrukken" zet `data-afdruk="volledig"` op het dashboard en haalt het
// bij `afterprint` weer weg. Daarbij #1512 (een grafiekkaart brak tussen kop en grafiek, omdat de ingeklapte
// waardentabel als datatabel telde) en #1513 ("Toon de waarden" stond op papier). jsdom rekent geen print-CSS uit:
// de regels zelf staan hieronder als tekst; tests/e2e/dashboard-afdrukken.spec.js meet ze in Chromium.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import dashboards from './fixtures/dashboards.json'
import opleidingen from './fixtures/dashboardOpleidingen.json'

vi.mock('react-chartjs-2', () => ({
  Bar: function BarStub() { return null },
  Line: function LineStub() { return null },
}))
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

const payloads = {}
vi.mock('../api', async importOriginal => ({
  ...(await importOriginal()),
  fetchDashboardData: vi.fn(async endpoint => payloads[endpoint] ?? {}),
}))

import { AfdrukKnop, DashboardShell, AFDRUKREGEL } from '../components/dashboards/shared/shell'
import { drukAf, AFDRUK_VOLLEDIG, hogeKaartenBreken, PRINT_HOOGTE } from '../afdrukUitklap'
import { InlineDashboardMijnInstelling } from '../components/dashboards/mijn-instelling/index'
import { InlineDashboardArbeidsmarkt } from '../components/dashboards/arbeidsmarkt-consolidated/index'
import { InlineDashboardNationaal } from '../components/dashboards/nationaal/index'
import { InlineDashboardOpleidingen } from '../components/dashboards/opleidingen/index'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} }

let root
let container
afterEach(() => {
  act(() => root?.unmount())
  container?.remove()
  root = container = undefined
  for (const k of Object.keys(payloads)) delete payloads[k]
  vi.restoreAllMocks()
})

async function toon(el) {
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(el) })
  await act(async () => { await new Promise(r => setTimeout(r, 0)) })
  return container
}

// De fixtures hebben geen bronblok; een payload met één bron laat het bronblok zien.
const metBron = (payload, bron = 'DUO') => ({ ...payload, bronnen: [{ bron, dataset: `${bron.toLowerCase()}-set`, titel: `Testbron ${bron}` }] })

const knop = naam => [...container.querySelectorAll('button')].find(b => b.textContent.trim() === naam)
const inhoud = () => container.querySelector('.dashboard-content')

// Wat de korte afdruk houdt: de directe kinderen van het dashboard met `data-afdruk-kort` (de print-CSS verbergt de
// rest), met hun koppen.
const korteBlokken = () => [...inhoud().children].filter(el => el.hasAttribute('data-afdruk-kort'))
const korteTekst = () => korteBlokken().map(el => el.textContent).join(' | ')
const korteKoppen = () => korteBlokken().flatMap(el => [...el.querySelectorAll('h2, h3')].map(h => h.textContent))
const alleKoppen = sel => [...inhoud().querySelectorAll(sel)].map(h => h.textContent)

function printCss() {
  const css = readFileSync(join(import.meta.dirname, '..', 'styles.css'), 'utf8')
  const begin = css.indexOf('@media print {')
  return css.slice(begin, css.indexOf('\n}\n', begin))
}

describe('de afdrukknoppen (#1540)', () => {
  it('twee knoppen met elk een eigen toegankelijke naam, met het toetsenbord te bedienen', async () => {
    await toon(createElement(AfdrukKnop))
    const knoppen = [...container.querySelectorAll('button')]
    expect(knoppen.map(b => b.textContent.trim())).toEqual(['Afdrukken (kort)', 'Volledig afdrukken'])
    for (const b of knoppen) {
      expect(b.getAttribute('type')).toBe('button')
      expect(b.hasAttribute('tabindex')).toBe(false)
      expect(b.disabled).toBe(false)
    }
  })

  it('"Afdrukken (kort)" drukt af zonder attribuut: de standaard van de print-CSS', async () => {
    await toon(createElement('div', null, createElement(AfdrukKnop), createElement('div', { className: 'dashboard-content' })))
    let tijdens
    const print = vi.spyOn(window, 'print').mockImplementation(() => { tijdens = inhoud().getAttribute('data-afdruk') })
    act(() => knop('Afdrukken (kort)').click())
    expect(print).toHaveBeenCalledTimes(1)
    expect(tijdens).toBeNull()
  })

  it('"Volledig afdrukken" zet data-afdruk="volledig" op het dashboard en afterprint haalt het weg', async () => {
    await toon(createElement('div', null, createElement(AfdrukKnop), createElement('div', { className: 'dashboard-content' })))
    let tijdens
    const print = vi.spyOn(window, 'print').mockImplementation(() => { tijdens = inhoud().getAttribute('data-afdruk') })
    act(() => knop('Volledig afdrukken').click())
    expect(print).toHaveBeenCalledTimes(1)
    expect(tijdens).toBe(AFDRUK_VOLLEDIG)
    // Een browser die asynchroon afdrukt: tot afterprint blijft het attribuut staan.
    expect(inhoud().getAttribute('data-afdruk')).toBe('volledig')
    act(() => { window.dispatchEvent(new Event('afterprint')) })
    expect(inhoud().hasAttribute('data-afdruk')).toBe(false)
  })

  it('afterprint tijdens print (synchroon, zoals Chromium): daarna is het scherm ongewijzigd', async () => {
    await toon(createElement('div', null, createElement(AfdrukKnop), createElement('div', { className: 'dashboard-content' })))
    vi.spyOn(window, 'print').mockImplementation(() => { window.dispatchEvent(new Event('afterprint')) })
    act(() => knop('Volledig afdrukken').click())
    expect(inhoud().hasAttribute('data-afdruk')).toBe(false)
    // Een tweede afterprint (Ctrl+P later) doet niets meer: de luisteraar is weg.
    inhoud().setAttribute('data-afdruk', 'iets')
    act(() => { window.dispatchEvent(new Event('afterprint')) })
    expect(inhoud().getAttribute('data-afdruk')).toBe('iets')
  })

  it('geeft print een fout, dan is het attribuut meteen weg en de fout niet ingeslikt', () => {
    const dashboard = document.createElement('div')
    dashboard.className = 'dashboard-content'
    document.body.appendChild(dashboard)
    const win = {
      document,
      print: () => { throw new Error('geen printer') },
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }
    expect(() => drukAf(win, { volledig: true })).toThrow('geen printer')
    expect(dashboard.hasAttribute('data-afdruk')).toBe(false)
    expect(win.removeEventListener).toHaveBeenCalledWith('afterprint', win.addEventListener.mock.calls[0][1])
    dashboard.remove()
  })

  it('kort na een onderbroken volledige afdruk: het attribuut gaat eraf', async () => {
    await toon(createElement('div', null, createElement(AfdrukKnop), createElement('div', { className: 'dashboard-content', 'data-afdruk': 'volledig' })))
    let tijdens
    vi.spyOn(window, 'print').mockImplementation(() => { tijdens = inhoud().getAttribute('data-afdruk') })
    act(() => knop('Afdrukken (kort)').click())
    expect(tijdens).toBeNull()
  })
})

describe('een kaart hoger dan een pagina (#1512)', () => {
  it('mag breken tijdens het afdrukken: data-afdruk-breekt bij beforeprint, weg bij afterprint', () => {
    const dashboard = document.createElement('div')
    dashboard.className = 'dashboard-content'
    const kaart = hoogte => {
      const k = document.createElement('div')
      k.className = 'chart-card'
      k.getBoundingClientRect = () => ({ height: hoogte })
      dashboard.appendChild(k)
      return k
    }
    const hoog = kaart(PRINT_HOOGTE + 1)
    const laag = kaart(400)
    document.body.appendChild(dashboard)
    const weg = hogeKaartenBreken()
    act(() => { window.dispatchEvent(new Event('beforeprint')) })
    expect(hoog.hasAttribute('data-afdruk-breekt')).toBe(true)
    expect(laag.hasAttribute('data-afdruk-breekt')).toBe(false)
    act(() => { window.dispatchEvent(new Event('afterprint')) })
    expect(hoog.hasAttribute('data-afdruk-breekt')).toBe(false)
    weg()
    act(() => { window.dispatchEvent(new Event('beforeprint')) })
    expect(hoog.hasAttribute('data-afdruk-breekt')).toBe(false)
    dashboard.remove()
  })

  it('de print-CSS: zo\'n kaart breekt, zijn kop blijft bij het begin van de grafiek', () => {
    const css = printCss()
    expect(css).toContain('.dashboard-content .chart-card[data-afdruk-breekt] { break-inside: auto; }')
    expect(css).toContain('.dashboard-content .chart-header { break-after: avoid; }')
  })
})

describe('de regel onder de printkop (#1540)', () => {
  it('staat naast het dashboard, met de afgesproken tekst', async () => {
    await toon(createElement(DashboardShell, { instelling: 'X', data: { gevonden: true } }, createElement('div', { className: 'dashboard-content' })))
    const regel = container.querySelector('.db-afdrukregel')
    expect(regel.textContent).toBe(AFDRUKREGEL)
    expect(AFDRUKREGEL).toBe('Korte afdruk: kerncijfers en trends. Alle onderdelen: kies Volledig afdrukken op het dashboard.')
    // Vóór het dashboard, zodat hij op papier onder de printkop staat.
    expect(regel.nextElementSibling.classList.contains('dashboard-content')).toBe(true)
  })
})

describe('de print-CSS', () => {
  it('kort is de standaard: zonder data-afdruk="volledig" valt alles weg wat niet kort gemarkeerd is', () => {
    const css = printCss()
    expect(css).toContain('.dashboard-content:not([data-afdruk="volledig"]) > :not([data-afdruk-kort]) { display: none !important; }')
    // De regel staat alleen in de korte afdruk, en op het scherm niet.
    expect(css).toMatch(/\.db-afdrukregel \{ display: block;/)
    expect(css).toContain('.db-afdrukregel:has(~ .dashboard-content[data-afdruk="volledig"]) { display: none; }')
    const scherm = readFileSync(join(import.meta.dirname, '..', 'styles.css'), 'utf8')
    expect(scherm).toContain('.db-afdrukregel { display: none; }')
    expect(scherm).toContain('.db-kort { display: contents; }')
  })

  it('Mijn instelling: de trendgrafieken twee aan twee, het dashboard op 90%, alleen in de korte afdruk', () => {
    const css = printCss()
    expect(css).toContain('.dashboard-content:not([data-afdruk="volledig"]):has(> .db-kort--naast) {')
    expect(css).toMatch(/:has\(> \.db-kort--naast\) \{[^}]*grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); column-gap: 8px;[^}]*zoom: \.9;/)
    expect(css).toContain('.dashboard-content:not([data-afdruk="volledig"]) > .db-kort--naast > .charts-grid { grid-column: auto; }')
  })

  it('het bronblok mag tussen twee bronnen breken, in twee kolommen; de titel blijft bij de eerste bron', () => {
    const css = printCss()
    expect(css).toContain('.dashboard-sources .dashboard-sources-list { display: block; columns: 2; column-gap: 16px; }')
    expect(css).toContain('.dashboard-sources .dashboard-sources-list li { break-inside: avoid;')
    expect(css).toContain('.dashboard-sources .dashboard-sources-title { break-after: avoid; }')
  })

  it('#1512: alleen een kaart met een zichtbare datatabel mag breken, niet een met de ingeklapte waardentabel', () => {
    const css = printCss()
    expect(css).not.toContain('.chart-card:has(.tabel-scroll) {')
    expect(css).toContain('.dashboard-content .chart-card:has(.tabel-scroll:not(.waarden-details .tabel-scroll)) { break-inside: auto; }')
    expect(css).toContain('.dashboard-content .chart-card, .dashboard-content .kpi-card { break-inside: avoid; }')
  })

  it('#1513: "Toon de waarden" staat niet op papier, ook niet in de volledige afdruk', () => {
    const css = printCss()
    expect(css).toContain('.dashboard-content .waarden-details > summary { display: none; }')
    expect(css).toContain('.dashboard-content .waarden-details:not([open]) { display: none; }')
    // Geen van beide hangt af van kort of volledig.
    expect(css).not.toMatch(/data-afdruk="volledig"\][^{]*waarden-details/)
  })
})

describe('de korte afdruk per dashboard (#1540)', () => {
  it('Mijn instelling: kerncijfers, de vier trendgrafieken met hun noten, badges en bronblok; de rest alleen volledig', async () => {
    payloads['/api/dashboard/regio'] = metBron(dashboards.regio)
    payloads['/api/dashboard/rendement'] = dashboards.rendement
    await toon(createElement(InlineDashboardMijnInstelling, { instelling: dashboards.regio.instelling }))
    expect(korteKoppen()).toEqual([
      'Kerncijfers',
      'Trends',
      'Ingeschrevenen per jaar',
      'Eerstejaars instroom per jaar',
      'Marktaandeel over tijd',
      'Gediplomeerden per jaar',
    ])
    // De vier trendgrafieken staan in blokken `naast`, de kop "Trends" alleen in de korte afdruk.
    const naast = [...inhoud().querySelectorAll(':scope > .db-kort--naast .chart-title')].map(h => h.textContent)
    expect(naast).toEqual(['Ingeschrevenen per jaar', 'Eerstejaars instroom per jaar', 'Marktaandeel over tijd', 'Gediplomeerden per jaar'])
    expect(inhoud().querySelector(':scope > .db-kort-kop h2').textContent).toBe('Trends')
    const tekst = korteTekst()
    expect(tekst).toContain('Provincie Utrecht*')
    expect(tekst).toContain('Bronnen')
    // Het bronblok staat onderaan.
    expect(korteBlokken().at(-1).classList.contains('dashboard-sources')).toBe(true)
    // Wat alleen in de volledige afdruk staat.
    for (const kop of ['Instroom en demografie', 'Diplomering', 'Instellingen in de vergelijking', 'Sectoren', 'Gender en diversiteit']) {
      expect(korteKoppen()).not.toContain(kop)
    }
    // Elke h2 van het dashboard staat in een blok: kort of volledig.
    expect(alleKoppen('h2')).toEqual(expect.arrayContaining(['Kerncijfers', 'Sectoren']))
  })

  it('Mijn instelling: een ondergrensnoot bij een kort blok gaat mee in de korte afdruk', async () => {
    const regio = structuredClone(dashboards.regio)
    regio.onderdrukt = { ingeschrevenen: { 2025: 2 }, eerstejaars: { 2025: 1 }, gediplomeerden: { 2024: 3 } }
    payloads['/api/dashboard/regio'] = regio
    payloads['/api/dashboard/rendement'] = dashboards.rendement
    await toon(createElement(InlineDashboardMijnInstelling, { instelling: regio.instelling }))
    const noten = [...inhoud().querySelectorAll('p.dashboard-noot')].filter(p => p.textContent.includes('ondergrens'))
    expect(noten.length).toBeGreaterThanOrEqual(3)
    for (const noot of noten) expect(noot.closest('[data-afdruk-kort]'), noot.textContent).not.toBeNull()
    // "ten minste" bij de kerncijfertegels.
    expect(korteTekst()).toContain('ten minste')
  })

  it('Mijn instelling, mbo: de tegel diploma\'s na drie jaar per eerstejaars staat in de korte afdruk', async () => {
    payloads['/api/dashboard/regio'] = dashboards.regio
    payloads['/api/dashboard/rendement'] = {
      instelling: dashboards.regio.instelling, gevonden: true, type: 'mbo',
      definitie: { naam: "Diploma's per eerstejaars", termijn: 3, definitie: 'Gediplomeerden in jaar t+3 gedeeld door de eerstejaars in jaar t.' },
      rendement_per_jaar: { 2020: 0.61, 2021: 0.63 },
      pseudo_cohorten: [{ instroom_jaar: 2021, instroom: 1000, gediplomeerden_t3: 630 }],
      perioden: dashboards.regio.perioden,
    }
    await toon(createElement(InlineDashboardMijnInstelling, { instelling: dashboards.regio.instelling }))
    expect(korteKoppen()).toContain("Diploma's per eerstejaars")
    expect(korteTekst()).toContain('63%')
    expect(korteTekst()).toContain('Definitie:')
    expect(korteKoppen()).not.toContain("Diploma's per eerstejaars over tijd")
  })

  it('Landelijk: positie en marktaandeel per sector, badges en bronblok; de trend en de ranking alleen volledig', async () => {
    payloads['/api/dashboard/nationaal'] = metBron(dashboards.nationaal)
    await toon(createElement(InlineDashboardNationaal, { instelling: dashboards.nationaal.instelling }))
    expect(korteKoppen()).toEqual(['Positie per sector', 'Marktaandeel', 'Marktaandeel per sector'])
    expect(korteTekst()).toContain('Landelijk overzicht')
    expect(korteBlokken().at(-1).classList.contains('dashboard-sources')).toBe(true)
    expect(alleKoppen('h2')).toEqual(expect.arrayContaining(['Trend', 'Ranking']))
  })

  it('Arbeidsmarkt: gediplomeerden en vacatures per sector, badges en bronblok', async () => {
    payloads['/api/dashboard/arbeidsmarktmatch'] = metBron(dashboards.arbeidsmarktmatch, 'CBS')
    payloads['/api/dashboard/regio'] = dashboards.regio
    await toon(createElement(InlineDashboardArbeidsmarkt, { instelling: dashboards.regio.instelling }))
    expect(korteKoppen()).toEqual(['Aanbod en vraag', 'Gediplomeerden en vacatures per sector'])
    expect(korteTekst()).toContain('vacatures (CBS) gaan over deze provincie')
    expect(korteBlokken().at(-1).classList.contains('dashboard-sources')).toBe(true)
  })

  it('Opleidingen: de overzichtstegels en het bronblok; de tabel per opleiding alleen volledig', async () => {
    payloads['/api/dashboard/opleidingen'] = opleidingen.hbo
    await toon(createElement(InlineDashboardOpleidingen, { instelling: 'Hogeschool Utrecht' }))
    expect(korteKoppen()).toEqual(['Overzicht'])
    expect(korteTekst()).toContain('Met numerus fixus')
    expect(korteBlokken().at(-1).classList.contains('dashboard-sources')).toBe(true)
    expect(alleKoppen('h2')).toEqual(expect.arrayContaining(['Opleidingen', 'Arbeidsmarkt', 'Toelating']))
  })
})
