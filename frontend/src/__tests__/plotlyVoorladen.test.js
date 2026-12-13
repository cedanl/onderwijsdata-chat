// @vitest-environment jsdom
// Plotly (1,4 MB gzip) laadt in de chat pas bij de eerste figuur; op een telefoon lag de download daarna nog op het
// kritieke pad. Nu start de chat het laden zodra het model de stap create_plot begint, en bij geen andere stap: een
// gesprek zonder grafiek haalt de chunk nooit op. De teller telt hoe vaak react-plotly.js echt geladen wordt.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'

const plotly = vi.hoisted(() => ({ imports: 0 }))

vi.mock('react-plotly.js', () => {
  plotly.imports += 1
  return { default: () => null }
})

vi.mock('../components/LazyPlot', async importOriginal => {
  const echt = await importOriginal()
  return { ...echt, preloadPlot: vi.fn(echt.preloadPlot) }
})

import { preloadPlot } from '../components/LazyPlot'
import { useChat } from '../hooks/useChat'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

class FakeWebSocket {
  static OPEN = 1
  static last = null
  constructor() {
    this.readyState = FakeWebSocket.OPEN
    this.sent = []
    FakeWebSocket.last = this
  }
  send(data) { this.sent.push(JSON.parse(data)) }
  close() {}
  emit(event) { this.onmessage({ data: JSON.stringify(event) }) }
}

let root
let chat

beforeEach(async () => {
  globalThis.WebSocket = FakeWebSocket
  preloadPlot.mockClear()
  function Harness() {
    chat = useChat()
    return null
  }
  root = createRoot(document.createElement('div'))
  await act(async () => { root.render(createElement(Harness)) })
})

afterEach(() => {
  act(() => root.unmount())
})

const stap = (ws, name) => {
  ws.emit({ type: 'tool_start', name, label: name })
  ws.emit({ type: 'tool_end', name, output: '' })
}

describe('useChat laadt Plotly voor bij create_plot', () => {
  // Eerst: de onthouden belofte in LazyPlot geldt voor de hele module, dus deze test meet vóór er iets geladen is.
  it('haalt de Plotly-chunk niet op in een gesprek zonder grafiek', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      for (const naam of ['search_catalog', 'get_duo_data', 'query_data', 'compute_kpi', 'run_analysis']) stap(ws, naam)
      ws.emit({ type: 'message_end', content: 'Het zijn er 36.201.' })
    })
    expect(preloadPlot).not.toHaveBeenCalled()
    expect(plotly.imports).toBe(0)
  })

  it('start het laden bij de stap create_plot, één keer, ook bij een tweede grafiek', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      stap(ws, 'get_duo_data')
    })
    expect(preloadPlot).not.toHaveBeenCalled()

    await act(async () => { ws.emit({ type: 'tool_start', name: 'create_plot', label: 'Grafiek maken' }) })
    expect(preloadPlot).toHaveBeenCalledTimes(1)
    await vi.waitFor(() => expect(plotly.imports).toBe(1))

    await act(async () => {
      ws.emit({ type: 'tool_end', name: 'create_plot', output: '' })
      ws.emit({ type: 'tool_start', name: 'create_plot', label: 'Grafiek maken' })
    })
    expect(preloadPlot).toHaveBeenCalledTimes(2)
    await act(async () => { await preloadPlot.mock.results[1].value })
    expect(plotly.imports).toBe(1)
    // De stap zelf staat gewoon in het bericht.
    expect(chat.messages.at(-1).tools.map(t => t.name)).toEqual(['get_duo_data', 'create_plot', 'create_plot'])
  })

  // Met de echte preloadPlot en een chunk die niet laadt (netwerkfout): een vi.fn rond preloadPlot zou de afwijzing zelf
  // al afvangen. Daarom een verse useChat en LazyPlot, met een react-plotly.js die faalt.
  it('een mislukte voorlading geeft geen onafgehandelde fout', async () => {
    const onafgehandeld = vi.fn()
    process.on('unhandledRejection', onafgehandeld)
    let wortel
    let vers
    try {
      vi.resetModules()
      vi.doUnmock('../components/LazyPlot')
      vi.doMock('react-plotly.js', () => {
        plotly.mislukt = (plotly.mislukt ?? 0) + 1
        throw new Error('Failed to fetch dynamically imported module')
      })
      vers = await import('react')
      const { createRoot: maakRoot } = await import('react-dom/client')
      const { useChat: verseUseChat } = await import('../hooks/useChat')
      let verseChat
      function Harness() {
        verseChat = verseUseChat()
        return null
      }
      wortel = maakRoot(document.createElement('div'))
      await vers.act(async () => { wortel.render(vers.createElement(Harness)) })
      const ws = FakeWebSocket.last
      await vers.act(async () => {
        ws.emit({ type: 'message_start' })
        ws.emit({ type: 'tool_start', name: 'create_plot', label: 'Grafiek maken' })
      })
      // Node meldt een onafgehandelde afwijzing na de microtaken; een macrotaak later is ze er of niet.
      await vi.waitFor(() => expect(plotly.mislukt).toBe(1))
      await new Promise(r => setTimeout(r, 20))
      expect(onafgehandeld).not.toHaveBeenCalled()
      expect(verseChat.messages.at(-1).tools.map(t => t.name)).toEqual(['create_plot'])
    } finally {
      if (wortel) await vers.act(async () => wortel.unmount())
      process.off('unhandledRejection', onafgehandeld)
      vi.doUnmock('react-plotly.js')
    }
  })
})
