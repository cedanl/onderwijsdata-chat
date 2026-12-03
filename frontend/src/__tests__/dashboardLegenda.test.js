// @vitest-environment jsdom
// #907: een klik op een legenda-item zet die reeks aan of uit, ook bij de eerste klik op een reeks die verborgen begint.
// Zes dashboardgrafieken hadden een eigen legendahandler die `meta.hidden = !meta.hidden` deed. Bij een reeks met
// `hidden: true` (de peers in de trend van diploma's per eerstejaars) is `meta.hidden` eerst null, dus de eerste klik zette hem op
// true en de reeks bleef weg.
// #1364: de legenda is een rij knoppen boven het canvas (Grafiek), met het toetsenbord te bedienen. De test rendert de
// drie dashboards met de fixtures, vangt elke grafiek die react-chartjs-2 zou tekenen, klikt elke legendaknop aan en
// kijkt in een echte Chart.js met de data en opties van na de klik of de reeks omging.
import { describe, it, expect, afterEach, beforeEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { Chart, registerables, BasicPlatform } from 'chart.js'
import dashboards from './fixtures/dashboards.json'

const getekend = vi.hoisted(() => [])
const payloads = vi.hoisted(() => ({}))
vi.mock('react-chartjs-2', async () => {
  const { createElement: maak } = await import('react')
  // Het canvas bewaart de laatste data en opties, zodat de test bij een legendaknop de grafiek eronder vindt.
  const stub = type => function GrafiekStub({ data, options }) {
    getekend.push({ type, data, options })
    return maak('canvas', { 'data-grafiek': type, ref: el => { if (el) el.props = { type, data, options } } })
  }
  return { Bar: stub('bar'), Line: stub('line') }
})
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))
vi.mock('../api', async importOriginal => ({
  ...(await importOriginal()),
  fetchDashboardData: vi.fn(async endpoint => payloads[endpoint.replace('/api/dashboard/', '')] ?? {}),
}))

import { InlineDashboardMijnInstelling, InlineDashboardArbeidsmarkt, InlineDashboardNationaal } from '../components/dashboards'

Chart.register(...registerables)
globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }

// Een canvas zonder DOM: Chart.js rekent de legenda en de zichtbaarheid uit, tekenen doet niets.
function nepCanvas() {
  const canvas = { width: 600, height: 300, style: {} }
  const opslag = { canvas, measureText: () => ({ width: 10 }) }
  canvas.getContext = () => new Proxy(opslag, {
    get: (doel, sleutel) => (sleutel in doel ? doel[sleutel] : () => {}),
    set: (doel, sleutel, waarde) => { doel[sleutel] = waarde; return true },
  })
  return canvas
}

function echteGrafiek({ type, data, options }) {
  return new Chart(nepCanvas(), {
    type,
    platform: BasicPlatform,
    data: structuredClone({ labels: data.labels, datasets: data.datasets.map(d => ({ ...d })) }),
    options: { ...options, animation: false, responsive: false },
  })
}

let root
let container

afterEach(() => {
  act(() => root?.unmount())
  container?.remove()
  root = container = undefined
  getekend.length = 0
})

beforeEach(() => {
  for (const k of Object.keys(payloads)) delete payloads[k]
  Object.assign(payloads, structuredClone(dashboards))
})

async function teken(Dashboard) {
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(Dashboard, { instelling: dashboards.regio.instelling })) })
  await act(async () => { await new Promise(r => setTimeout(r, 0)) })
  return [...container.querySelectorAll('.db-legenda')]
}

// Het canvas onder een legenda en of de reeks van een knop daar te zien is, in een echte Chart.js.
const canvasVan = legenda => legenda.nextElementSibling.querySelector('canvas[data-grafiek]')

function zichtbaar(canvas, label) {
  const chart = echteGrafiek(canvas.props)
  try {
    return chart.isDatasetVisible(canvas.props.data.datasets.findIndex(d => d.label === label))
  } finally {
    chart.destroy()
  }
}

function klikElkeKnop(legenda) {
  const canvas = canvasVan(legenda)
  return [...legenda.querySelectorAll('button')].map(knop => {
    const label = knop.textContent
    const voor = { zichtbaar: zichtbaar(canvas, label), pressed: knop.getAttribute('aria-pressed') }
    act(() => knop.click())
    return { label, voor, na: { zichtbaar: zichtbaar(canvas, label), pressed: knop.getAttribute('aria-pressed') } }
  })
}

describe('legenda van de dashboardgrafieken (#907, #1364)', () => {
  it.each([
    ['Mijn instelling', InlineDashboardMijnInstelling],
    ['Arbeidsmarkt', InlineDashboardArbeidsmarkt],
    ['Landelijk', InlineDashboardNationaal],
  ])('%s: één klik op een legendaknop zet elke reeks om, ook een die verborgen begint', async (_naam, Dashboard) => {
    const legendas = await teken(Dashboard)
    expect(legendas.length).toBeGreaterThan(0)
    // Elke grafiek met een legenda heeft knoppen; Chart.js tekent er zelf geen.
    const metLegenda = getekend.filter(g => g.data?.datasets?.length > 1 && g.options?.plugins?.legend?.display !== false)
    expect(metLegenda).toEqual([])
    for (const legenda of legendas) {
      expect(canvasVan(legenda).props.options.plugins.legend.display).toBe(false)
      for (const { label, voor, na } of klikElkeKnop(legenda)) {
        expect({ label, zichtbaar: na.zichtbaar }).toEqual({ label, zichtbaar: !voor.zichtbaar })
        expect({ label, pressed: na.pressed }).toEqual({ label, pressed: String(na.zichtbaar) })
        expect({ label, pressed: voor.pressed }).toEqual({ label, pressed: String(voor.zichtbaar) })
      }
    }
  })

  it('de peers in de trend van diploma\'s per eerstejaars beginnen verborgen en verschijnen bij de eerste klik', async () => {
    // Alleen mbo heeft deze trend (#898); de fixture is een hogeschool, dus hier een mbo-payload met twee cohorten.
    payloads.rendement = {
      instelling: payloads.regio.instelling, gevonden: true, type: 'mbo',
      definitie: { naam: "Diploma's na 3 jaar per eerstejaars", termijn: 3 },
      rendement_per_jaar: { 2021: 0.9, 2022: 0.88 },
      benchmark_rendement: { 2021: 0.8, 2022: 0.85 },
      peers_rendement: { Albeda: { 2021: 0.94, 2022: 0.94 }, Zadkine: { 2022: 0.89 } },
    }
    const legendas = await teken(InlineDashboardMijnInstelling)
    const trend = legendas.find(l => [...l.querySelectorAll('button')].some(k => k.textContent === 'Albeda'))
    expect(canvasVan(trend).props.data.datasets.filter(d => d.hidden).map(d => d.label)).toEqual(['Albeda', 'Zadkine'])
    const peerKlikken = klikElkeKnop(trend).filter(k => ['Albeda', 'Zadkine'].includes(k.label))
    expect(peerKlikken).toEqual([
      { label: 'Albeda', voor: { zichtbaar: false, pressed: 'false' }, na: { zichtbaar: true, pressed: 'true' } },
      { label: 'Zadkine', voor: { zichtbaar: false, pressed: 'false' }, na: { zichtbaar: true, pressed: 'true' } },
    ])
  })
})
