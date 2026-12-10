// @vitest-environment jsdom
// Onderdrukte diplomacellen in de arbeidsmarktmatch: DUO publiceert aantallen van 1 tot en met 4 niet, de backend telt
// zo'n cel niet mee en meldt per sector hoeveel lege cellen in de diplomajaren vallen
// (`onderdrukt.gediplomeerden_per_sector`). Het aanbod van zo'n sector is een ondergrens: "ten minste" in de tooltip
// en in de tabel van "Gediplomeerden en vacatures per sector", met de noot eronder. Een sector zonder lege cel niet.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import dashboards from './fixtures/dashboards.json'
import { AANBOD_VRAAG_DUIDING } from './fixtures/aanbodVraagDuiding'

const getekend = []
vi.mock('react-chartjs-2', () => ({
  Bar: function BarStub(props) { getekend.push(props); return null },
  Line: function LineStub() { return null },
}))
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

const payloads = {}
vi.mock('../api', async importOriginal => ({
  ...(await importOriginal()),
  fetchDashboardData: vi.fn(async endpoint => payloads[endpoint] ?? {}),
}))

import { InlineDashboardArbeidsmarkt } from '../components/dashboards'
import { buildSupplyDemandData } from '../components/dashboards/shared/chart-builders'
import { ONDERDRUKT_UITLEG } from '../components/dashboards/shared/ondergrens'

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

async function arbeidsmarkt(onderdrukt) {
  payloads['/api/dashboard/arbeidsmarktmatch'] = {
    ...dashboards.arbeidsmarktmatch,
    aanbod_vraag_duiding: AANBOD_VRAAG_DUIDING,
    ...(onderdrukt && { onderdrukt: { gediplomeerden_per_sector: onderdrukt } }),
  }
  payloads['/api/dashboard/regio'] = dashboards.regio
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(InlineDashboardArbeidsmarkt, { instelling: dashboards.arbeidsmarktmatch.instelling })) })
  await act(async () => { await new Promise(r => setTimeout(r, 0)) })
}

const KAART = 'Gediplomeerden en vacatures per sector'
const kaart = () => [...container.querySelectorAll('.chart-card')].find(el => el.querySelector('.chart-title')?.textContent === KAART)
const aanbodGrafiek = () => getekend.find(p => p.data?.datasets?.[0]?.label === 'Gediplomeerden')
const tooltip = (grafiek, dataIndex) => grafiek.options.plugins.tooltip.callbacks.label({
  raw: grafiek.data.datasets[0].data[dataIndex], dataIndex, dataset: grafiek.data.datasets[0], datasetIndex: 0,
})
const tabelRij = label => [...kaart().querySelectorAll('.figuur-tabel tbody tr')].find(tr => tr.cells[0].textContent === label)

describe('het aanbod met onderdrukte diplomacellen is een ondergrens', () => {
  it('markeert alleen de sector met lege cellen in de bouwsteen', () => {
    const data = buildSupplyDemandData({ TECHNIEK: 50, ECONOMIE: 40 }, { TECHNIEK: 10, ECONOMIE: 10 }, { ECONOMIE: 2 })

    expect(data.datasets[0].ondergrens).toEqual([false, true])
    expect(data.datasets[1].ondergrens).toBeUndefined()
    expect(data.onderdrukt).toEqual({ Economie: 2 })
  })

  it('zegt "ten minste" in de tooltip en in de tabel, alleen bij die sector, met de noot eronder', async () => {
    await arbeidsmarkt({ TAAL_EN_CULTUUR: 3 })

    const grafiek = aanbodGrafiek()
    const labels = grafiek.data.labels
    expect(tooltip(grafiek, labels.indexOf('Taal en cultuur'))).toBe(' ten minste 64')
    expect(tooltip(grafiek, labels.indexOf('Techniek'))).toBe(' 1.111')

    expect(tabelRij('Taal en cultuur').cells[1].textContent).toBe('ten minste 64')
    expect(tabelRij('Techniek').cells[1].textContent).toBe('1.111')
    expect(tabelRij('Taal en cultuur').cells[2].textContent).toBe('1.875')  // de vacatures zijn geen ondergrens

    const noot = [...kaart().querySelectorAll('[role="note"]')].map(n => n.textContent).find(t => t.includes(ONDERDRUKT_UITLEG))
    expect(noot).toBe(`Ten minste bij Taal en cultuur (${ONDERDRUKT_UITLEG}).`)
  })

  it('zonder lege cellen geen markering en geen noot', async () => {
    await arbeidsmarkt(undefined)

    const grafiek = aanbodGrafiek()
    for (let i = 0; i < grafiek.data.labels.length; i++) expect(tooltip(grafiek, i)).not.toContain('ten minste')
    expect(kaart().textContent).not.toContain('ten minste')
    expect(kaart().textContent).not.toContain(ONDERDRUKT_UITLEG)
  })
})
