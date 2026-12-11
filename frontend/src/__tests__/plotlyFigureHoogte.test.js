// @vitest-environment jsdom
// #1649: op een telefoon bleef een liggende staafgrafiek 340 px hoog na een wisseling van gesprek (lade, Zoeken,
// "Ga verder met"), met over elkaar lopende namen. Oorzaak: Plotly.Plots.resize (react-plotly's resize bij het
// monteren, en de ResizeObserver van `responsive` bij elke maatwisseling) doet `delete gd.layout.height`, en gd.layout
// is het layout-object dat PlotlyFigure zelf onthoudt. De volgende render las de hoogte uit dat object en viel terug
// op 340. De stub hieronder doet wat Plotly doet: gd.layout is het doorgegeven object, en resize() haalt de hoogte
// eruit en meldt een relayout met autosize.
import { describe, it, expect, afterEach, beforeEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { chatFigureLayout } from '../figureLayout'

const plotly = vi.hoisted(() => ({ gd: null, props: null }))

vi.mock('react-plotly.js', async () => {
  const { createElement: h, useEffect, useRef } = await import('react')
  return {
    default: function PlotStub(props) {
      const ref = useRef(null)
      const vorige = useRef(null)
      plotly.props = props
      useEffect(() => {
        const gd = ref.current
        plotly.gd = gd
        // Plotly.react: gd.layout wordt het object dat de component meegeeft, niet een kopie.
        if (vorige.current !== props.layout) gd.layout = props.layout
        if (vorige.current === null) props.onInitialized?.({ data: props.data, layout: gd.layout }, gd)
        vorige.current = props.layout
      })
      return h('div', { ref, className: 'js-plotly-plot', style: props.style })
    },
  }
})

import { PlotlyFigure } from '../components/PlotlyFigure'

// Wat Plotly.Plots.resize doet (plots.js): zonder vaste breedte gaan breedte en hoogte uit gd.layout, en volgt een
// relayout met autosize, die een plotly_relayout-gebeurtenis geeft.
function resize() {
  const gd = plotly.gd
  if (gd.layout.width && gd.layout.height) return
  delete gd.layout.width
  delete gd.layout.height
  plotly.props.onRelayout?.({ autosize: true })
}

globalThis.IS_REACT_ACT_ENVIRONMENT = true
window.matchMedia ??= q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

// 318 px kolom op een telefoon van 390 px; useElementWidth rondt af op 16 px.
const KOLOM = 318
const BREEDTE = 304

const naam = (soort, i) => `${soort} voor Toegepaste Wetenschappen en Kunsten in de Randstad nummer ${i + 1}`
const liggend = (soort, n) => {
  const namen = Array.from({ length: n }, (_, i) => naam(soort, i))
  return {
    data: [{ type: 'bar', orientation: 'h', x: namen.map((_, i) => 40 + i), y: namen }],
    layout: { title: { text: `${soort} per instelling` } },
  }
}

let root
let container

beforeEach(() => {
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get: () => KOLOM })
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  root = null
  delete HTMLElement.prototype.clientWidth
  plotly.gd = null
  plotly.props = null
})

async function render(figuur, voorbehoud = []) {
  if (!root) {
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
  }
  await act(async () => {
    root.render(createElement(PlotlyFigure, { figureJson: JSON.stringify(figuur), label: 'Staaf', voorbehoud }))
  })
}

const verwacht = figuur => chatFigureLayout(figuur, false, BREEDTE).height
const stijlHoogte = () => plotly.props.style.height

describe('PlotlyFigure: hoogte van een liggende staafgrafiek op een telefoon (#1649)', () => {
  it('houdt de hoogte uit chatFigureLayout na Plotly\'s resize en een volgende render', async () => {
    const figuur = liggend('Hogeschool', 18)
    expect(verwacht(figuur)).toBeGreaterThan(18 * 2 * 14)
    await render(figuur)
    expect(stijlHoogte()).toBe(verwacht(figuur))
    expect(plotly.gd.layout.height).toBe(verwacht(figuur))

    await act(async () => resize())
    // Een render van het bericht eromheen (een nieuwe voorbehoud-array) tekent de grafiek opnieuw.
    await render(figuur, ['Voorlopige cijfers.'])

    expect(stijlHoogte()).toBe(verwacht(figuur))
    expect(plotly.gd.layout.height).toBe(verwacht(figuur))
  })

  it('na een wisseling van gesprek (andere figuur in dezelfde plek) heeft de grafiek de hoogte van de nieuwe figuur', async () => {
    const eerste = liggend('Hogeschool', 15)
    const tweede = liggend('Universiteit', 36)
    await render(eerste)
    await act(async () => resize())

    await render(tweede)
    await act(async () => resize())
    await render(tweede, ['Voorlopige cijfers.'])

    expect(verwacht(tweede)).toBeGreaterThan(36 * 2 * 14)
    expect(stijlHoogte()).toBe(verwacht(tweede))
    expect(plotly.gd.layout.height).toBe(verwacht(tweede))
  })

  it('een grafiek zonder eigen hoogte blijft 340 px, ook na resize', async () => {
    const staaf = { data: [{ type: 'bar', x: ['mbo', 'hbo', 'wo'], y: [5, 4, 3] }], layout: { title: { text: 'Kort' } } }
    await render(staaf)
    await act(async () => resize())
    await render(staaf, ['Voorlopige cijfers.'])

    expect(stijlHoogte()).toBe(340)
    expect(plotly.gd.layout.height).toBeUndefined()
  })
})
