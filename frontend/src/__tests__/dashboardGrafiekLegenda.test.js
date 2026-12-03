// @vitest-environment jsdom
// #1364: de legenda van een dashboardgrafiek stond op het canvas van Chart.js en werkte alleen met de muis (WCAG 2.1.1).
// Grafiek tekent haar nu zelf: per reeks een <button> met het label als naam en aria-pressed voor zichtbaar; Chart.js
// krijgt `legend.display: false` en per reeks `hidden` uit de knop. react-chartjs-2 is nagebootst: een canvas dat de
// laatste data en opties bewaart.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'

const getekend = vi.hoisted(() => [])
vi.mock('react-chartjs-2', async () => {
  const { createElement: maak } = await import('react')
  const Canvas = ({ data, options, ...canvas }) => {
    getekend.push({ data, options })
    return maak('canvas', { role: 'img', ...canvas })
  }
  return { Line: Canvas, Bar: Canvas }
})
import { Grafiek } from '../components/dashboards/shared/grafiek'
import { buildPeerLinesOpts, buildIndexChartOpts } from '../components/dashboards/shared/index'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const DATA = {
  labels: ['2023', '2024'],
  datasets: [
    { label: 'Hogeschool Utrecht', data: [1, 2], borderColor: '#2563EB' },
    { label: 'Gemiddelde hogescholen', data: [3, 4], borderColor: '#64748B', borderDash: [5, 5] },
    { label: 'Hogeschool van Amsterdam', data: [5, 6], borderColor: '#94A3B8', hidden: true },
  ],
}
const MET_LEGENDA = { plugins: { legend: { display: true, position: 'top', labels: { color: '#374151', boxWidth: 14 } } } }

let root
let container

afterEach(() => {
  act(() => root?.unmount())
  container?.remove()
  root = container = undefined
  getekend.length = 0
})

function teken(props) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  act(() => root.render(createElement(Grafiek, { soort: 'line', hoogte: 200, titel: 'Ingeschrevenen per jaar', ...props })))
}

const knoppen = () => [...container.querySelectorAll('button[aria-pressed]')]
const knop = naam => knoppen().find(k => k.textContent === naam)
const laatste = () => getekend.at(-1)
const verborgen = () => laatste().data.datasets.map(d => Boolean(d.hidden))

describe('de legenda van Grafiek is een rij knoppen (#1364)', () => {
  it('een knop per reeks, met het label als naam en aria-pressed voor zichtbaar', () => {
    teken({ data: DATA, options: MET_LEGENDA })

    expect(knoppen().map(k => k.textContent)).toEqual(['Hogeschool Utrecht', 'Gemiddelde hogescholen', 'Hogeschool van Amsterdam'])
    for (const k of knoppen()) expect(k.getAttribute('type')).toBe('button')
    expect(knoppen().map(k => k.getAttribute('aria-pressed'))).toEqual(['true', 'true', 'false'])
    // De kleur staat erbij voor wie ziet, niet in de naam.
    expect(knop('Hogeschool Utrecht').querySelector('[aria-hidden="true"]').style.borderTopColor).toBeTruthy()
  })

  it('Chart.js tekent geen eigen legenda meer', () => {
    teken({ data: DATA, options: MET_LEGENDA })

    expect(laatste().options.plugins.legend.display).toBe(false)
    expect(laatste().options.plugins.legend.labels).toEqual(MET_LEGENDA.plugins.legend.labels)
    expect(MET_LEGENDA.plugins.legend.display).toBe(true) // de opties van de aanroeper blijven heel
    expect(verborgen()).toEqual([false, false, true])
  })

  it('een reeks die labels.filter weglaat, krijgt geen knop (buildPeerLinesOpts: alleen de eigen lijn)', () => {
    teken({ data: DATA, options: buildPeerLinesOpts(false, 'Hogeschool Utrecht') })

    expect(knoppen().map(k => k.textContent)).toEqual(['Hogeschool Utrecht'])
    expect(laatste().options.plugins.legend.display).toBe(false)
  })

  it.each([
    ['display: false', { plugins: { legend: { display: false } } }],
    ['zonder legend', { plugins: {} }],
    ['zonder plugins', {}],
  ])('geen knoppen bij %s', (_geval, options) => {
    teken({ data: DATA, options })

    expect(knoppen()).toHaveLength(0)
    expect(container.querySelector('.db-legenda')).toBeNull()
    expect(laatste().options).toBe(options)
  })

  it('een klik zet de reeks uit en aria-pressed op false; een tweede klik zet beide terug', () => {
    teken({ data: DATA, options: buildIndexChartOpts(false) })

    act(() => knop('Hogeschool Utrecht').click())
    expect(knop('Hogeschool Utrecht').getAttribute('aria-pressed')).toBe('false')
    expect(verborgen()).toEqual([true, false, true])

    act(() => knop('Hogeschool Utrecht').click())
    expect(knop('Hogeschool Utrecht').getAttribute('aria-pressed')).toBe('true')
    expect(verborgen()).toEqual([false, false, true])
  })

  it('een reeks die verborgen begint, verschijnt bij de eerste klik (#907)', () => {
    teken({ data: DATA, options: MET_LEGENDA })

    act(() => knop('Hogeschool van Amsterdam').click())
    expect(knop('Hogeschool van Amsterdam').getAttribute('aria-pressed')).toBe('true')
    expect(verborgen()).toEqual([false, false, false])

    act(() => knop('Hogeschool van Amsterdam').click())
    expect(verborgen()).toEqual([false, false, true])
  })

  it('beschrijving en waardentabel houden elke reeks, ook een verborgen', () => {
    teken({ data: DATA, options: MET_LEGENDA })
    act(() => knop('Hogeschool Utrecht').click())

    expect(container.querySelector('canvas').getAttribute('aria-label')).toContain('Hogeschool Utrecht')
    expect(container.querySelector('canvas').getAttribute('aria-label')).toContain('Hogeschool van Amsterdam')
  })

  it('de legenda staat boven het canvas, als groep met een naam', () => {
    teken({ data: DATA, options: MET_LEGENDA })

    const groep = container.querySelector('[role="group"]')
    expect(groep.getAttribute('aria-label')).toMatch(/Legenda/)
    expect(groep.compareDocumentPosition(container.querySelector('canvas')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })
})
