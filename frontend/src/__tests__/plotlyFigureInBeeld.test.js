// @vitest-environment jsdom
// Een gesprek met twee grafieken hield een telefoon seconden vast: Plotly tekende elke grafiek meteen, ook ver onder de
// vouw. Nu tekent een grafiek pas als ze bijna in beeld is (useInBeeld), met tot dan een lege plaats van haar hoogte, en
// blijft ze getekend als ze weer uit beeld scrolt. IntersectionObserver is nagebootst, zoals in dashboardMiniatuur.
import { describe, it, expect, afterEach, beforeEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { KAART_HOOGTE } from '../kaartBeeld'

const plotly = vi.hoisted(() => ({ montages: 0, props: null }))

vi.mock('react-plotly.js', async () => {
  const { createElement: h, useEffect } = await import('react')
  return {
    default: function PlotStub(props) {
      plotly.props = props
      // Een montage is een Plotly.newPlot; een tweede montage zou de grafiek opnieuw tekenen.
      useEffect(() => { plotly.montages += 1 }, [])
      return h('div', { className: 'plot-stub', style: props.style })
    },
  }
})

import { PlotlyFigure } from '../components/PlotlyFigure'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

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

// Meldt aan elke actieve waarnemer van `el` dat het element (bijna) in beeld is of niet.
async function inBeeld(el, ja) {
  await act(async () => {
    for (const w of waarnemers) if (!w.weg && w.elementen.includes(el)) w.cb([{ isIntersecting: ja, target: el }])
  })
  // Plotly laadt lazy; wacht tot de stub er is (of niet).
  await act(async () => { await new Promise(r => setTimeout(r, 0)) })
}

const staaf = {
  data: [{ type: 'bar', name: 'Studenten', x: ['mbo', 'hbo', 'wo'], y: [5, 4, 3] }],
  layout: { title: { text: 'Studenten per sector' } },
}
const kaart = {
  data: [{ type: 'choroplethmap', locations: ['PV20'], z: [1], geojson: { type: 'FeatureCollection', features: [] } }],
  layout: { title: { text: 'Studenten per provincie' }, map: { center: { lat: 52.2, lon: 5.3 }, zoom: 6 } },
}

async function render(figuur) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => {
    root.render(createElement(PlotlyFigure, { figureJson: JSON.stringify(figuur), label: 'Grafiek aangemaakt' }))
  })
  await act(async () => { await new Promise(r => setTimeout(r, 0)) })
}

const beeld = () => container.querySelector('.plotly-figure-wrap > [role="img"]')

beforeEach(() => {
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
  plotly.montages = 0
  plotly.props = null
})

afterEach(async () => {
  await act(async () => { root?.unmount() })
  container?.remove()
  root = null
  delete globalThis.IntersectionObserver
  delete window.matchMedia
})

describe('PlotlyFigure tekent pas als ze bijna in beeld is', () => {
  beforeEach(nabootsen)

  it('tekent buiten beeld niet, met een lege plaats van de hoogte van de grafiek', async () => {
    await render(staaf)
    expect(container.querySelector('.plot-stub')).toBeNull()
    expect(plotly.montages).toBe(0)
    const plaats = container.querySelector('.plotly-figure-plaats')
    expect(plaats.style.height).toBe('340px')
    expect(plaats.getAttribute('role')).toBeNull()
    expect(plaats.textContent).toBe('')
  })

  it('houdt buiten beeld de wrapper, het label, de CSV-knop en de tabel zichtbaar', async () => {
    await render(staaf)
    expect(container.querySelector('.plotly-figure-wrap')).not.toBeNull()
    expect(container.textContent).toContain('Grafiek aangemaakt')
    expect(container.querySelector('.csv-download-btn')).not.toBeNull()
    expect(container.querySelector('details.waarden-details table')).not.toBeNull()
    expect(beeld().getAttribute('aria-label')).toBeTruthy()
  })

  it('kijkt met een marge rond het scherm, zodat de grafiek tekent vlak voor ze in beeld scrolt', async () => {
    await render(staaf)
    const actief = waarnemers.filter(w => !w.weg && w.elementen.includes(beeld()))
    expect(actief).toHaveLength(1)
    expect(actief[0].opties.rootMargin).toBe('300px')
  })

  it('tekent zodra ze bijna in beeld komt, op de plaats van de lege ruimte', async () => {
    await render(staaf)
    await inBeeld(beeld(), true)
    expect(container.querySelector('.plot-stub')).not.toBeNull()
    expect(container.querySelector('.plotly-figure-plaats')).toBeNull()
    expect(plotly.props.style.height).toBe(340)
    expect(plotly.montages).toBe(1)
  })

  it('blijft getekend als ze weer uit beeld scrolt, zonder opnieuw te tekenen', async () => {
    await render(staaf)
    await inBeeld(beeld(), true)
    await inBeeld(beeld(), false)
    expect(container.querySelector('.plot-stub')).not.toBeNull()
    expect(plotly.montages).toBe(1)
    // Getekend is getekend: de waarnemer is gestopt.
    expect(waarnemers.every(w => w.weg)).toBe(true)
  })

  it('geeft een kaart buiten beeld de hoogte van de kaart', async () => {
    await render(kaart)
    expect(container.querySelector('.plot-stub')).toBeNull()
    expect(container.querySelector('.plotly-figure-plaats').style.height).toBe(`${KAART_HOOGTE}px`)
  })

  it('geeft een liggende staafgrafiek met eigen hoogte die hoogte als lege plaats', async () => {
    await render({ ...staaf, layout: { ...staaf.layout, height: 620 } })
    expect(container.querySelector('.plotly-figure-plaats').style.height).toBe('620px')
  })
})

describe('PlotlyFigure zonder IntersectionObserver', () => {
  it('tekent meteen, zoals in een oude browser', async () => {
    delete globalThis.IntersectionObserver
    await render(staaf)
    expect(container.querySelector('.plot-stub')).not.toBeNull()
    expect(container.querySelector('.plotly-figure-plaats')).toBeNull()
  })
})
