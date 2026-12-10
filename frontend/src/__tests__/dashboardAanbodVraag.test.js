// @vitest-environment jsdom
// #1541: "Gediplomeerden en vacatures per sector" blijft, als feiten zonder oordeelwoord: dezelfde waarden als voor
// #1541, en de waardentabel noemt bij een sector met een gedeelde bedrijfstak het deel en de andere sectoren (een
// bedrijfstak bij meer sectoren telt per sector naar rato mee, #455). De staafgrafiek van de verhouding met drempels
// (#949, tot #1541 in dit bestand als dashboardMatchGrafiek) is weg.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import dashboards from './fixtures/dashboards.json'
import { ARBEIDSMARKT_MBO } from './fixtures/arbeidsmarktMbo'
import { AANBOD_VRAAG_DUIDING } from './fixtures/aanbodVraagDuiding'

// Zoals react-chartjs-2 zich gedraagt: een canvas met role="img"; data en opties zijn hier na te lezen.
const getekend = []
vi.mock('react-chartjs-2', async () => {
  const { createElement: maak } = await import('react')
  const Canvas = ({ data, options, plugins, ...canvas }) => {
    getekend.push({ data, options, plugins })
    return maak('canvas', { role: 'img', ...canvas })
  }
  return { Line: Canvas, Bar: Canvas }
})
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

const payloads = {}
vi.mock('../api', async importOriginal => ({
  ...(await importOriginal()),
  fetchDashboardData: vi.fn(async endpoint => payloads[endpoint] ?? {}),
}))

import { InlineDashboardArbeidsmarkt } from '../components/dashboards'
import { deelWoord, gedeeldeBedrijfstakkenToelichting } from '../components/dashboards/shared/chart-builders'
import { metToelichting } from '../components/dashboards/shared/grafiek-figuur'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }

let root
let container

afterEach(() => {
  act(() => root?.unmount())
  container?.remove()
  root = container = undefined
  getekend.length = 0
  for (const k of Object.keys(payloads)) delete payloads[k]
})

async function arbeidsmarkt(lading) {
  payloads['/api/dashboard/arbeidsmarktmatch'] = { ...lading, aanbod_vraag_duiding: AANBOD_VRAAG_DUIDING }
  payloads['/api/dashboard/regio'] = dashboards.regio
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(InlineDashboardArbeidsmarkt, { instelling: lading.instelling })) })
  await act(async () => { await new Promise(r => setTimeout(r, 0)) })
}

const KAART = 'Gediplomeerden en vacatures per sector'
const aanbodGrafiek = () => getekend.findLast(p => p.data?.datasets?.[0]?.label === 'Gediplomeerden')
const waardentabel = () => container.querySelector(`[role="region"][aria-label="Waarden: ${KAART}"] table`)
const tabelRij = sector => [...waardentabel().querySelectorAll('tbody tr')].find(tr => tr.cells[0].textContent === sector)

describe('gediplomeerden en vacatures per sector (#1541)', () => {
  it('heeft dezelfde waarden als voor #1541 op de hbo-fixture', async () => {
    await arbeidsmarkt(dashboards.arbeidsmarktmatch)

    const { labels, datasets } = aanbodGrafiek().data
    // Aflopend op gediplomeerden (buildSupplyDemandData); Sectoroverstijgend heeft geen vacatures (geen bedrijfstak).
    expect(labels).toEqual(['Economie', 'Gezondheidszorg', 'Techniek', 'Onderwijs', 'Gedrag en maatschappij', 'Sectoroverstijgend', 'Taal en cultuur'])
    expect(datasets.map(d => d.label)).toEqual(['Gediplomeerden', 'Vacatures (bedrijfstakken)'])
    expect(datasets[0].data).toEqual([1865, 1395, 1111, 936, 426, 108, 64])
    expect(datasets[1].data).toEqual([12250, 3262, 6550, 1050, 4162, null, 1875])
  })

  it('de waardentabel noemt bij een gedeelde bedrijfstak het deel en de andere sectoren', async () => {
    await arbeidsmarkt(dashboards.arbeidsmarktmatch)

    const koppen = [...waardentabel().querySelectorAll('thead th')].map(th => th.textContent)
    expect(koppen).toEqual(['Sector', 'Gediplomeerden', 'Vacatures (bedrijfstakken)', 'Gedeelde bedrijfstakken'])
    expect(tabelRij('Taal en cultuur').cells[3].textContent).toBe('J Informatie en communicatie: de helft, gedeeld met Techniek')
    expect(tabelRij('Techniek').cells[3].textContent).toBe(
      'J Informatie en communicatie: de helft, gedeeld met Taal en cultuur; M Specialistische zakelijke diensten: een kwart, gedeeld met Economie, Recht, Natuur',
    )
    // Een sector zonder gedeelde bedrijfstak: een lege cel; de toelichting is tekst, geen getal.
    expect(tabelRij('Onderwijs').cells[3].textContent).toBe('')
    expect(tabelRij('Techniek').cells[3].className).toBe('')
    expect(tabelRij('Techniek').cells[1].className).toBe('getal')
  })

  it('mbo: "G Handel: de helft, gedeeld met …"', async () => {
    await arbeidsmarkt(ARBEIDSMARKT_MBO)

    expect(tabelRij('Handel en ondernemerschap').cells[3].textContent).toBe('G Handel: de helft, gedeeld met Mobiliteit en voertuigen')
    expect(aanbodGrafiek().data.datasets[0].data).toEqual([1200, 900, 400, 350, 300, 120])
  })

  it('noemt onder de grafiek de koppeltabel en dat een vacature bij de werkgever telt, zonder oordeelwoord', async () => {
    await arbeidsmarkt(dashboards.arbeidsmarktmatch)

    const kaart = [...container.querySelectorAll('.chart-card')].find(el => el.querySelector('.chart-title')?.textContent === KAART)
    expect(kaart.querySelector('.db-koppeltabel').textContent).toContain('Een vacature telt bij de bedrijfstak van de werkgever, niet bij het beroep.')
    expect(kaart.textContent).not.toMatch(/schaarste|evenwicht|overaanbod|drempel|aansluiting/i)
  })
})

describe('de toelichting in woorden', () => {
  it('het deel van een gedeelde bedrijfstak', () => {
    expect([2, 3, 4, 5].map(deelWoord)).toEqual(['de helft', 'een derde', 'een kwart', '1/5'])
  })

  it('zonder gedeelde bedrijfstak geen kolom', () => {
    expect(gedeeldeBedrijfstakkenToelichting({})).toBeNull()
    expect(gedeeldeBedrijfstakkenToelichting(undefined)).toBeNull()
    const tabel = { kolommen: ['Sector', 'Gediplomeerden'], rijen: [['Techniek', 5]], labels: 1 }
    expect(metToelichting(tabel, null)).toBe(tabel)
    expect(metToelichting(tabel, { kolom: 'X', perLabel: { Economie: 'iets' } })).toBe(tabel)
  })
})
