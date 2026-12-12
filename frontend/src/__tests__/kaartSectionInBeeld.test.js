// @vitest-environment jsdom
// Mijn instelling laadde Plotly en tekende de kaart van "Locaties" meteen bij het openen, ook als die sectie ver onder de
// vouw stond: een telefoon liep seconden vast. Nu laden Plotly en de basiskaart pas als de sectie bijna in beeld is, en
// dan tegelijk, niet na elkaar. IntersectionObserver is nagebootst; de basiskaart wacht op een eigen belofte.
import { describe, it, expect, afterEach, beforeEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'

const nep = vi.hoisted(() => ({ montages: 0, basiskaart: null, klaar: null }))

vi.mock('react-plotly.js', async () => {
  const { createElement: h, useEffect } = await import('react')
  return {
    default: function PlotStub(props) {
      useEffect(() => { nep.montages += 1 }, [])
      return h('div', { className: 'plot-stub', style: props.style })
    },
  }
})

vi.mock('../components/LazyPlot', async importOriginal => {
  const echt = await importOriginal()
  return { ...echt, preloadPlot: vi.fn(echt.preloadPlot) }
})

vi.mock('../basiskaart', async importOriginal => {
  const echt = await importOriginal()
  return {
    ...echt,
    laadBasiskaart: vi.fn(naam => {
      nep.basiskaart = new Promise(r => { nep.klaar = r }).then(() => echt.laadBasiskaart(naam))
      return nep.basiskaart
    }),
  }
})

import { preloadPlot } from '../components/LazyPlot'
import { laadBasiskaart } from '../basiskaart'
import { KaartSection } from '../components/dashboards/shared/charts-kaart'
import { KAART_HOOGTE } from '../components/dashboards/shared/kaart-figuur'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const figuur = JSON.stringify({
  data: [
    { type: 'scattergeo', mode: 'markers+text', meta: 'eigen', name: 'Hogeschool Utrecht', lon: [5.11], lat: [52.09], text: ['Hogeschool Utrecht'] },
  ],
  layout: {
    height: 340,
    geo: { scope: 'europe', resolution: 50 },
    meta: {
      data: [{ Instelling: 'Hogeschool Utrecht', Plaats: 'Utrecht', Rol: 'eigen instelling' }],
      zonder_locatie: ['Hogeschool Ergens'],
    },
  },
})

let waarnemers
let root
let container

function nabootsen() {
  waarnemers = []
  globalThis.IntersectionObserver = class {
    constructor(cb, opties) {
      this.cb = cb
      this.opties = opties
      this.elementen = []
      this.weg = false
      waarnemers.push(this)
    }
    observe(el) { this.elementen.push(el) }
    disconnect() { this.weg = true }
  }
}

const kaart = () => container.querySelector('.chart-card')
const actief = () => waarnemers.filter(w => !w.weg && w.elementen.includes(kaart()))
const wacht = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })

async function inBeeld(ja) {
  await act(async () => { for (const w of actief()) w.cb([{ isIntersecting: ja, target: kaart() }]) })
}

async function render() {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(KaartSection, { figureJson: figuur })) })
  await wacht()
}

// Laat de basiskaart klaar zijn en wacht tot Plotly (lazy) getekend heeft.
async function basiskaartKlaar() {
  await act(async () => { nep.klaar(); await nep.basiskaart })
  for (let i = 0; i < 50 && !container.querySelector('.plot-stub'); i++) await wacht()
}

beforeEach(() => {
  nabootsen()
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
  delete window.PlotlyGeoAssets
  nep.montages = 0
  nep.basiskaart = null
  nep.klaar = null
  preloadPlot.mockClear()
  laadBasiskaart.mockClear()
})

afterEach(async () => {
  await act(async () => { root?.unmount() })
  container?.remove()
  delete globalThis.IntersectionObserver
  delete window.matchMedia
})

describe('KaartSection laadt pas als de sectie bijna in beeld is', () => {
  it('laadt buiten beeld geen Plotly en geen basiskaart, en monteert de kaart niet', async () => {
    await render()
    expect(preloadPlot).not.toHaveBeenCalled()
    expect(laadBasiskaart).not.toHaveBeenCalled()
    expect(container.querySelector('.plot-stub')).toBeNull()
    expect(nep.montages).toBe(0)
  })

  it('houdt buiten beeld de hoogte van de kaart, de tabel en de melding "Niet op de kaart"', async () => {
    await render()
    expect(container.querySelector('[role="img"]').style.minHeight).toBe(`${KAART_HOOGTE}px`)
    expect(container.querySelectorAll('details.waarden-details table tbody tr')).toHaveLength(1)
    expect(container.querySelector('.kaart-zonder-locatie').textContent)
      .toBe('Niet op de kaart, want de plaats is onbekend: Hogeschool Ergens.')
  })

  it('kijkt met een ruime marge, zodat het laden begint vóór de kaart in beeld scrolt', async () => {
    await render()
    expect(actief()).toHaveLength(1)
    expect(parseInt(actief()[0].opties.rootMargin, 10)).toBeGreaterThanOrEqual(300)
  })

  it('start de basiskaart en Plotly tegelijk zodra de sectie bijna in beeld is, vóór de basiskaart klaar is', async () => {
    await render()
    await inBeeld(true)
    // Beide in dezelfde effectronde: de basiskaart is nog niet klaar, en toch laadt Plotly al.
    expect(laadBasiskaart).toHaveBeenCalledWith('europe_50m')
    expect(preloadPlot).toHaveBeenCalledTimes(1)
    expect(container.querySelector('.plot-stub')).toBeNull()

    await basiskaartKlaar()
    expect(container.querySelector('.plot-stub')).not.toBeNull()
    expect(window.PlotlyGeoAssets.topojson.europe_50m.type).toBe('Topology')
  })

  it('houdt de kaart getekend als de sectie weer uit beeld scrolt', async () => {
    await render()
    await inBeeld(true)
    await basiskaartKlaar()
    await inBeeld(false)
    await wacht()
    expect(container.querySelector('.plot-stub')).not.toBeNull()
    expect(nep.montages).toBe(1)
    expect(laadBasiskaart).toHaveBeenCalledTimes(1)
  })
})

describe('KaartSection zonder IntersectionObserver', () => {
  it('laadt meteen, zoals in een oude browser', async () => {
    delete globalThis.IntersectionObserver
    await render()
    expect(preloadPlot).toHaveBeenCalledTimes(1)
    expect(laadBasiskaart).toHaveBeenCalledTimes(1)
    await basiskaartKlaar()
    expect(container.querySelector('.plot-stub')).not.toBeNull()
  })
})
