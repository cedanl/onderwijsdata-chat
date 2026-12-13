// @vitest-environment jsdom
// Mijn instelling (ho) zegt wat de payload al weet (#1340, #1341): het bronblok noemt per reeks het DUO-bestand uit
// `bestandskeuze`, per jaar als het bestand wisselt; de kaart Geslachtsverhouding noemt de onbekenden en een afwijking
// van de ingeschrevenen.
import { describe, it, expect, afterEach, beforeEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { InlineDashboardMijnInstelling } from '../components/dashboards/mijn-instelling'
import { DashboardSources, bestandsRegels } from '../components/dashboards/shared/shell'
import { DemografieKpis } from '../components/dashboards/shared/kpis'

vi.mock('react-chartjs-2', () => ({ Bar: () => null, Line: () => null }))
vi.mock('react-plotly.js', () => ({ default: () => null }))

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const antwoord = body => ({ status: 200, ok: true, json: async () => body })

let root
let container

beforeEach(() => {
  localStorage.clear()
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  vi.unstubAllGlobals()
})

async function render(element, payloads = {}) {
  vi.stubGlobal('fetch', vi.fn(path => Promise.resolve(antwoord(payloads[path.split('?')[0]] ?? { gevonden: true }))))
  await act(async () => { root.render(element) })
}

const duo = (dataset, titel) => ({
  bron: 'DUO', dataset, titel, url: `https://onderwijsdata.duo.nl/datasets/${dataset}`,
  peilmoment: null, peildatum: null, voorlopig: false, voorlopig_jaren: [],
})
const P01 = duo('p01hoinges', 'Ingeschrevenen hoger onderwijs')
const P02 = duo('p02ho1ejrs', 'Eerstejaars hoger onderwijs')
const P04 = duo('p04hogdipl', 'Gediplomeerden in het hoger onderwijs')

// Zoals data/dashboards/duo_bronnen.py (ho_bestandskeuze) ze geeft; JSON maakt van de jaren tekst. De ingeschrevenen wisselen
// van bestand na 2021; eerstejaars en gediplomeerden niet. Een titel met " + " is één jaar uit twee bestanden.
const NIVEAU = 'Ingeschrevenen hbo en wo naar niveau opleiding'
const VORM = 'Ingeschrevenen hbo en wo naar opleidingsvorm'
const EJ = 'Eerstejaars hbo en wo per instelling'
const DIPL = 'Gediplomeerden hbo + Gediplomeerden wo'
const BESTANDSKEUZE = {
  ingeschrevenen: { 2021: NIVEAU, 2022: VORM, 2023: VORM, 2024: VORM, 2025: VORM },
  eerstejaars: { 2021: EJ, 2022: EJ, 2023: EJ, 2024: EJ, 2025: EJ },
  gediplomeerden: { 2021: DIPL, 2022: DIPL, 2023: DIPL, 2024: DIPL },
}

const regelsOnder = dataset => {
  const li = [...container.querySelectorAll('.dashboard-sources-list > li')].find(l => l.textContent.includes(`(${dataset})`))
  return [...li.querySelectorAll('.dashboard-sources-bestand')].map(d => d.textContent)
}

describe('bestandsRegels: per reeks de titels, per jaar als het bestand wisselt (#1340)', () => {
  it('geeft zonder wissel alleen de titel, één keer', () => {
    expect(bestandsRegels(BESTANDSKEUZE.eerstejaars)).toEqual([EJ])
    expect(bestandsRegels(BESTANDSKEUZE.gediplomeerden)).toEqual([DIPL])
  })

  it('geeft bij een wissel een regel per jaarbereik, opeenvolgende jaren samen', () => {
    expect(bestandsRegels(BESTANDSKEUZE.ingeschrevenen)).toEqual([`2021: ${NIVEAU}`, `2022–2025: ${VORM}`])
  })

  it('noemt een titel die terugkomt één keer, met al haar jaren; een gat breekt het bereik', () => {
    expect(bestandsRegels({ 2020: 'A', 2021: 'A', 2022: 'B', 2023: 'A', 2025: 'A' })).toEqual(['2020–2021, 2023, 2025: A', '2022: B'])
  })

  it('geeft niets zonder jaren', () => {
    expect(bestandsRegels(undefined)).toEqual([])
    expect(bestandsRegels({})).toEqual([])
  })
})

describe('het bronblok van Mijn instelling (ho) noemt de bestanden uit bestandskeuze (#1340)', () => {
  it('noemt elke titel onder zijn dataset, één keer, en bij een wissel per jaar', async () => {
    await render(createElement(InlineDashboardMijnInstelling, { instelling: 'X' }), {
      // De lijst van bronnen[].bestanden noemt meer dan de bestandskeuze gebruikte: die telt niet.
      '/api/dashboard/regio': { gevonden: true, type: 'ho', bronnen: [{ ...P01, bestanden: ['Ander bestand'] }, P02, P04], bestandskeuze: BESTANDSKEUZE },
      '/api/dashboard/rendement': { gevonden: true, type: 'ho', bronnen: [P01, P04] },
    })

    expect(regelsOnder('p01hoinges')).toEqual([`2021: ${NIVEAU}`, `2022–2025: ${VORM}`])
    expect(regelsOnder('p02ho1ejrs')).toEqual([EJ])
    expect(regelsOnder('p04hogdipl')).toEqual([DIPL])
    const bron = container.querySelector('.dashboard-sources').textContent
    for (const titel of [NIVEAU, VORM, EJ, DIPL]) expect(bron.split(titel)).toHaveLength(2)
    expect(bron).not.toContain('Ander bestand')
  })

  it('is zonder bestandskeuze ongewijzigd', async () => {
    await render(createElement(DashboardSources, { sources: [P01, P04] }))
    const zonder = container.innerHTML
    expect(container.querySelectorAll('.dashboard-sources-bestand')).toHaveLength(0)

    await render(createElement(DashboardSources, { sources: [P01, P04], bestandskeuze: undefined }))
    expect(container.innerHTML).toBe(zonder)
  })

  it('noemt geen bestand onder een dataset die niet in de bestandskeuze staat', async () => {
    const mbo = duo('gediplomeerde-mbo-studenten', 'Gediplomeerde mbo-studenten')
    await render(createElement(DashboardSources, { sources: [mbo, P01], bestandskeuze: { ingeschrevenen: { 2025: VORM } } }))
    expect(regelsOnder('gediplomeerde-mbo-studenten')).toEqual([])
    expect(regelsOnder('p01hoinges')).toEqual([VORM])
  })
})

describe('de kaart Geslachtsverhouding noemt onbekenden en een afwijking van de ingeschrevenen (#1341)', () => {
  // RUG 2025/26: 172 met geslacht onbekend; vrouw + man + onbekend is 9 minder dan de ingeschrevenen.
  const kaart = props => act(() => root.render(createElement(DemografieKpis, {
    pctVrouw: 55.1, laatsteJaar: 2025, perioden: { ingeschrevenen: 'schooljaar' }, ...props,
  })))

  it('noemt het aantal onbekend en dat het percentage over vrouwen en mannen gaat', () => {
    kaart({ vrouw: 17800, man: 14519, onbekend: 172, ingeschrevenenLaatsteJaar: 17800 + 14519 + 172 })
    const tekst = container.textContent
    expect(tekst).toContain('Het percentage gaat over vrouwen en mannen; 172 met geslacht onbekend tellen niet mee.')
    expect(tekst).not.toContain('geslacht-bestand')
  })

  it('zegt bij een verschil met de ingeschrevenen dat de verdeling uit het geslacht-bestand van DUO komt', () => {
    kaart({ vrouw: 17800, man: 14519, onbekend: 172, ingeschrevenenLaatsteJaar: 17800 + 14519 + 172 + 9 })
    const tekst = container.textContent
    expect(tekst).toContain('172 met geslacht onbekend')
    expect(tekst).toContain('De verdeling komt uit het geslacht-bestand van DUO; dat telt 9 studenten minder dan de ingeschrevenen.')
  })

  it('noemt een verschil ook zonder onbekenden, in enkelvoud', () => {
    kaart({ vrouw: 100, man: 102, onbekend: 0, ingeschrevenenLaatsteJaar: 201 })
    const tekst = container.textContent
    expect(tekst).toContain('dat telt 1 student meer dan de ingeschrevenen.')
    expect(tekst).not.toContain('onbekend')
  })

  it('zegt niets extra zonder onbekenden en zonder verschil', () => {
    kaart({ vrouw: 100, man: 100, onbekend: 0, ingeschrevenenLaatsteJaar: 200 })
    const tekst = container.textContent
    expect(tekst).not.toContain('onbekend')
    expect(tekst).not.toContain('geslacht-bestand')
    expect(container.querySelectorAll('[data-testid^="geslachtnoot"]')).toHaveLength(0)
  })

  it('haalt onbekend en de ingeschrevenen van het jaar van de kaart uit de payload', async () => {
    await render(createElement(InlineDashboardMijnInstelling, { instelling: 'X' }), {
      '/api/dashboard/regio': {
        gevonden: true, type: 'ho', laatste_jaar: 2025,
        ingeschrevenen: { 2024: 50000, 2025: 32500 },
        geslacht: { VROUW: 17800, MAN: 14519, ONBEKEND: 172 },
        bronnen: [P01],
      },
      '/api/dashboard/rendement': { gevonden: true, type: 'ho', bronnen: [P01] },
    })
    const tekst = container.textContent
    expect(tekst).toContain('172 met geslacht onbekend tellen niet mee.')
    expect(tekst).toContain('dat telt 9 studenten minder dan de ingeschrevenen.')
  })
})
