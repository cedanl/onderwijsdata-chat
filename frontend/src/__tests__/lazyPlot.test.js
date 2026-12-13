// @vitest-environment jsdom
// #512: Plotly (1,4 MB gzip) laadt pas bij de eerste figuur; de plaatsvervanger
// houdt de hoogte vast zodat de layout niet springt.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'

vi.mock('react-plotly.js', () => ({
  default: (props) => createElement('div', { 'data-testid': 'plot', style: props.style }),
}))

import LazyPlot from '../components/LazyPlot'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

let root
let container

afterEach(() => {
  act(() => root.unmount())
  container.remove()
})

async function toon(props) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  // Twee act-rondes: één voor de Suspense-fallback, één voor de opgeloste lazy import.
  await act(async () => { root.render(createElement(LazyPlot, props)) })
  await act(async () => {})
}

describe('LazyPlot', () => {
  it('rendert de grafiek zodra de lazy chunk er is', async () => {
    await toon({ data: [], layout: {}, style: { width: '100%', height: 340 } })
    expect(container.querySelector('[data-testid="plot"]')).not.toBeNull()
  })

  it('geeft de stijl met vaste hoogte door aan grafiek én plaatsvervanger', async () => {
    await toon({ data: [], style: { width: '100%', height: 480 } })
    const plot = container.querySelector('[data-testid="plot"]')
    expect(plot.style.height).toBe('480px')
  })
})

// De lazy import wordt per module-instantie onthouden; voor een hangende of mislukte
// chunk laadt elke test daarom React en LazyPlot opnieuw met een eigen mock.
async function laadMet(plotlyModule) {
  vi.resetModules()
  vi.doMock('react-plotly.js', plotlyModule)
  const { createElement: maak, act: actie, Component } = await import('react')
  const { createRoot: maakRoot } = await import('react-dom/client')
  const { default: Vers } = await import('../components/LazyPlot')
  const houder = document.createElement('div')
  document.body.appendChild(houder)
  const wortel = maakRoot(houder)
  return {
    houder,
    wortel,
    actie,
    toon: async (props, ouder = Vers) => {
      await actie(async () => { wortel.render(maak(ouder, props)) })
    },
    maak,
    Component,
    LazyPlot: Vers,
  }
}

describe('LazyPlot plaatsvervanger en fout', () => {
  let pagina

  afterEach(async () => {
    if (pagina) await pagina.actie(async () => pagina.wortel.unmount())
    pagina?.houder.remove()
    pagina = null
    vi.doUnmock('react-plotly.js')
    vi.restoreAllMocks()
  })

  it('toont zolang Plotly laadt een melding voor hulptechnologie en houdt de hoogte vast', async () => {
    pagina = await laadMet(() => new Promise(() => {}))
    await pagina.toon({ style: { width: '100%', height: 480 } })
    const status = pagina.houder.querySelector('[role="status"]')
    expect(status.textContent).toBe('Grafiek wordt geladen…')
    expect(status.getAttribute('aria-busy')).toBe('true')
    expect(status.style.minHeight).toBe('480px')
  })

  it('geeft de plaatsvervanger een minimumhoogte als de aanroeper alleen een breedte meegeeft', async () => {
    pagina = await laadMet(() => new Promise(() => {}))
    await pagina.toon({ style: { width: '100%' } })
    expect(pagina.houder.querySelector('[role="status"]').style.minHeight).toBe('340px')
  })

  it('toont een korte melding als de chunk niet te laden is, zonder de ouder te laten crashen', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    pagina = await laadMet(() => { throw new Error('Failed to fetch dynamically imported module') })
    const { maak, Component, LazyPlot } = pagina
    const ouderGevangen = vi.fn()
    class Ouder extends Component {
      static getDerivedStateFromError() { return {} }
      componentDidCatch(...args) { ouderGevangen(...args) }
      render() { return maak('section', { 'data-testid': 'ouder' }, maak(LazyPlot, { style: { width: '100%', height: 340 } }), maak('p', null, 'rest van de pagina')) }
    }
    await pagina.toon({}, Ouder)

    const melding = pagina.houder.querySelector('[role="alert"]')
    expect(melding.textContent).toBe('De grafiek kon niet worden geladen; vernieuw de pagina.')
    expect(pagina.houder.textContent).toContain('rest van de pagina')
    expect(ouderGevangen).not.toHaveBeenCalled()
  })
})


// Voorladen: de chat start Plotly al bij de stap create_plot, de kaart van Mijn instelling als ze bijna in beeld is.
// Eén download: preloadPlot onthoudt de belofte en lazy() wacht op dezelfde. Elke test laadt LazyPlot vers, zodat de
// onthouden belofte van een vorige test niet meetelt.
describe('preloadPlot', () => {
  let pagina

  afterEach(async () => {
    if (pagina) await pagina.actie(async () => pagina.wortel.unmount())
    pagina?.houder.remove()
    pagina = null
    vi.doUnmock('react-plotly.js')
    vi.restoreAllMocks()
  })

  async function laadTeller(fabriek) {
    const teller = { keer: 0 }
    pagina = await laadMet(() => {
      teller.keer += 1
      return fabriek(teller.keer)
    })
    const { preloadPlot } = await import('../components/LazyPlot')
    return { teller, preloadPlot }
  }

  const stub = () => ({ default: (props) => createElement('div', { 'data-testid': 'plot', style: props.style }) })

  it('start de import één keer en geeft elke aanroep dezelfde belofte', async () => {
    const { teller, preloadPlot } = await laadTeller(stub)
    const eerste = preloadPlot()
    const tweede = preloadPlot()
    expect(tweede).toBe(eerste)
    await eerste
    expect(preloadPlot()).toBe(eerste)
    expect(teller.keer).toBe(1)
  })

  it('laat de grafiek na een voorlading geen tweede keer laden', async () => {
    const { teller, preloadPlot } = await laadTeller(stub)
    await preloadPlot()
    await pagina.toon({ style: { width: '100%', height: 340 } })
    await pagina.actie(async () => {})
    expect(pagina.houder.querySelector('[data-testid="plot"]')).not.toBeNull()
    expect(teller.keer).toBe(1)
  })

  it('zet een mislukte voorlading terug, zodat de grafiek het daarna opnieuw probeert en tekent', async () => {
    const { teller, preloadPlot } = await laadTeller(keer => {
      if (keer === 1) throw new Error('Failed to fetch dynamically imported module')
      return stub()
    })
    const mislukt = preloadPlot()
    await expect(mislukt).rejects.toThrow()
    expect(preloadPlot()).not.toBe(mislukt)
    await pagina.toon({ style: { width: '100%', height: 340 } })
    await pagina.actie(async () => {})
    expect(pagina.houder.querySelector('[data-testid="plot"]')).not.toBeNull()
    expect(pagina.houder.querySelector('[role="alert"]')).toBeNull()
    expect(teller.keer).toBe(2)
  })
})
