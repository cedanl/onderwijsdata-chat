// @vitest-environment jsdom
// #1506: het mbo deelt in in leerwegen (BOL, BBL), niet in sectoren. Landelijk zei bij een mbo-instelling toch
// "Positie per sector" en "Marktaandeel per sector"; bij hbo en wo blijven het sectoren.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import dashboards from './fixtures/dashboards.json'

function GrafiekStub({ data }) {
  return createElement('div', { role: 'img' }, (data?.datasets ?? []).map(d => d.label).join(' | '))
}
vi.mock('react-chartjs-2', () => ({ Bar: props => GrafiekStub(props), Line: props => GrafiekStub(props) }))
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

const payloads = {}
vi.mock('../api', async importOriginal => ({
  ...(await importOriginal()),
  fetchDashboardData: vi.fn(async endpoint => payloads[endpoint] ?? {}),
}))

import { InlineDashboardNationaal, indelingNationaal } from '../components/dashboards/nationaal/index'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} }
globalThis.ResizeObserver ??= class { observe() {} disconnect() {} }

let root
let container
afterEach(() => {
  act(() => root?.unmount())
  container?.remove()
  root = container = undefined
  delete window.matchMedia
})

async function nationaal(payload) {
  payloads['/api/dashboard/nationaal'] = payload
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(InlineDashboardNationaal, { instelling: payload.instelling })) })
  await act(async () => { await new Promise(r => setTimeout(r, 0)) })
}

// Een mbo-payload: dezelfde vorm als die van het hbo, met de leerwegen als indeling.
const leerwegen = { BOL: { 2024: 9000, 2025: 9100 }, BBL: { 2024: 2000, 2025: 2100 } }
const MBO = {
  ...dashboards.nationaal,
  instelling: 'ROC Midden Nederland',
  type: 'mbo',
  populatie: { soort: 'mbo', n: 60 },
  eigen_sectoren: leerwegen,
  sectoren_landelijk: { BOL: { 2024: 300000, 2025: 301000 }, BBL: { 2024: 90000, 2025: 91000 } },
  eigen_positie: { BOL: 3, BBL: 5 },
  positie_populatie: { BOL: 60, BBL: 58 },
}

const titels = () => [...container.querySelectorAll('.chart-title, .db-sectie-titel, h2, h3')].map(k => k.textContent)
const tabelkoppen = () => [...container.querySelectorAll('th')].map(th => th.textContent)

describe('Landelijk noemt de indeling van het eigen type (#1506)', () => {
  it('zegt leerweg bij het mbo, nergens "per sector"', async () => {
    await nationaal(MBO)
    const tekst = container.textContent
    expect(tekst).toContain('Positie per leerweg')
    expect(tekst).toContain('Marktaandeel per leerweg')
    expect(tekst).toContain('Eigen leerwegen over tijd')
    expect(tekst).not.toMatch(/per sector|sector\/leerweg|Eigen sectoren/i)
    expect(tabelkoppen()).not.toContain('Sector')
    expect(titels().join(' ')).not.toMatch(/sector/i)
  })

  it.each([['hbo', dashboards.nationaal], ['wo', { ...dashboards.nationaal, populatie: { soort: 'wo', n: 14 } }]])(
    'houdt bij het %s de sectoren', async (_soort, payload) => {
      await nationaal(payload)
      const tekst = container.textContent
      expect(tekst).toContain('Positie per sector')
      expect(tekst).toContain('Marktaandeel per sector')
      expect(tekst).toContain('Eigen sectoren over tijd')
      expect(tekst).not.toMatch(/leerweg/i)
    },
  )

  it('de indeling volgt alleen het type', () => {
    expect(indelingNationaal({ soort: 'mbo' })).toEqual({ enkel: 'leerweg', meer: 'leerwegen', kop: 'Leerweg' })
    expect(indelingNationaal({ soort: 'hbo' }).enkel).toBe('sector')
    expect(indelingNationaal(undefined).enkel).toBe('sector')
  })
})
