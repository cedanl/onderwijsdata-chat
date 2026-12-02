// @vitest-environment jsdom
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { useChat, REPORT_TIMEOUT_MS } from '../hooks/useChat'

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
let container
let chat

async function mount() {
  function Harness() {
    chat = useChat()
    return null
  }
  root = createRoot(container)
  await act(async () => { root.render(createElement(Harness)) })
}

beforeEach(async () => {
  globalThis.WebSocket = FakeWebSocket
  container = document.createElement('div')
  await mount()
})

afterEach(() => {
  act(() => root.unmount())
})

const assistantMessages = () => chat.messages.filter(m => m.role === 'assistant')

describe('useChat streaming', () => {
  it('keeps every delta when message_end arrives in the same batch', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'D' })
      ws.emit({ type: 'text_delta', content: 'U' })
      ws.emit({ type: 'text_delta', content: 'O' })
      ws.emit({ type: 'message_end', content: 'DUO' })
    })
    const [msg] = assistantMessages()
    expect(msg.content).toBe('DUO')
    expect(msg.done).toBe(true)
  })

  it('treats message_end content as the final text', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { ws.emit({ type: 'message_start' }) })
    await act(async () => { ws.emit({ type: 'text_delta', content: 'de registratie van' }) })
    await act(async () => {
      ws.emit({ type: 'message_end', content: 'de registratie van studiekeuze en -financiering.' })
    })
    expect(assistantMessages()[0].content).toBe('de registratie van studiekeuze en -financiering.')
  })

  // #565: a fixed answer from code keeps that mark, so a restored chat names no model under it either.
  it('marks a fixed answer from code as vast, and only that one', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'vaste uitleg', vast: true })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'modelantwoord' })
    })
    const [vast, gewoon] = assistantMessages()
    expect(vast.vast).toBe(true)
    expect(gewoon).not.toHaveProperty('vast')
  })

  it('applies late updates to their own message when the next one has started', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'eerste' })
      ws.emit({ type: 'message_end', content: 'eerste' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'tweede' })
      ws.emit({ type: 'message_end', content: 'tweede' })
    })
    expect(assistantMessages().map(m => m.content)).toEqual(['eerste', 'tweede'])
    expect(assistantMessages().every(m => m.done)).toBe(true)
  })
})

describe('useChat deltabuffer bij bewaren (#520)', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('leest de gebufferde tekst mee wanneer het frame nog niet draaide (verborgen tab)', async () => {
    vi.stubGlobal('requestAnimationFrame', () => 1)
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'Half ' })
      ws.emit({ type: 'text_delta', content: 'antwoord' })
    })
    expect(assistantMessages()[0].content).toBe('')

    const bewaard = chat.withBufferedText(chat.messages)

    expect(bewaard.at(-1).content).toBe('Half antwoord')
    expect(assistantMessages()[0].content).toBe('')
  })

  it('geeft de berichten ongewijzigd terug zonder lopend antwoord of buffer', async () => {
    const ws = FakeWebSocket.last
    expect(chat.withBufferedText(chat.messages)).toBe(chat.messages)
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'Klaar' })
      ws.emit({ type: 'message_end', content: 'Klaar' })
    })
    expect(chat.withBufferedText(chat.messages)).toBe(chat.messages)
  })
})

describe('useChat report errors', () => {
  it('shows a report error as a lasting chat message, not a toast', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'report_generating' })
      ws.emit({ type: 'report_error', message: 'Rapport kon niet worden gemaakt. Probeer het opnieuw.' })
    })
    const [msg] = assistantMessages()
    expect(msg.content).toBe('Rapport kon niet worden gemaakt. Probeer het opnieuw.')
    expect(msg.isError).toBe(true)
    expect(chat.toasts).toEqual([])
    expect(chat.reportBusy).toBe(false)
    expect(msg).not.toHaveProperty('herstel')
  })

  // #515: a refused report can be made again from its message.
  it('keeps the herstel of a refused report on its message', async () => {
    const ws = FakeWebSocket.last
    const tekst = 'De cijfers in het rapport klopten niet met de laatste analyse, daarom heb ik het niet getoond.'
    await act(async () => {
      ws.emit({ type: 'report_generating' })
      ws.emit({ type: 'report_error', message: tekst, herstel: 'rapport' })
    })
    const [msg] = assistantMessages()
    expect(msg).toMatchObject({ content: tekst, isError: true, herstel: 'rapport' })
    expect(chat.reportBusy).toBe(false)
  })

  // #219: report_ready never came, and the button kept saying "wordt gegenereerd" for good.
  describe('when report_ready never comes', () => {
    afterEach(() => vi.useRealTimers())

    it('ends the wait after the timeout with a message, stops the server and frees the button', async () => {
      vi.useFakeTimers()
      const ws = FakeWebSocket.last
      await act(async () => { chat.generateReport('tester') })
      await act(async () => { ws.emit({ type: 'report_generating' }) })
      expect(chat.reportBusy).toBe(true)

      await act(async () => { vi.advanceTimersByTime(REPORT_TIMEOUT_MS - 1) })
      expect(chat.reportBusy).toBe(true)
      await act(async () => { vi.advanceTimersByTime(1) })

      expect(chat.reportBusy).toBe(false)
      const [msg] = assistantMessages()
      expect(msg.isError).toBe(true)
      expect(msg.content).toMatch(/rapport.*niet.*klaar.*opnieuw/is)
      expect(ws.sent).toContainEqual({ action: 'stop' })
    })

    it('ignores what the stopped server still sends after the timeout', async () => {
      vi.useFakeTimers()
      const ws = FakeWebSocket.last
      await act(async () => { chat.generateReport('tester') })
      await act(async () => { vi.advanceTimersByTime(REPORT_TIMEOUT_MS) })
      await act(async () => {
        ws.emit({ type: 'report_error', message: 'Rapport kon niet worden gemaakt. Probeer het opnieuw.' })
        ws.emit({ type: 'report_ready', spec: { titel: 'te laat' } })
      })

      expect(assistantMessages()).toHaveLength(1)
      expect(chat.reportSpec).toBeNull()
    })

    it('does not fire after the report arrived in time', async () => {
      vi.useFakeTimers()
      const ws = FakeWebSocket.last
      await act(async () => { chat.generateReport('tester') })
      await act(async () => { ws.emit({ type: 'report_ready', spec: { titel: 'R' } }) })
      await act(async () => { vi.advanceTimersByTime(REPORT_TIMEOUT_MS * 2) })

      expect(chat.reportSpec).toEqual({ titel: 'R' })
      expect(assistantMessages()).toEqual([])
      expect(ws.sent).not.toContainEqual({ action: 'stop' })
    })

    it('says so when the connection drops while the report is being made', async () => {
      const ws = FakeWebSocket.last
      await act(async () => { chat.generateReport('tester') })
      await act(async () => {
        ws.readyState = 3
        ws.onclose({ code: 1006 })
      })

      expect(chat.reportBusy).toBe(false)
      expect(assistantMessages()[0].content).toMatch(/verbinding.*rapport/is)
    })
  })
})

// #339: a report takes one to two minutes; the wait shows progress and can be cancelled.
describe('useChat report progress and cancel', () => {
  it('counts the steps of the report run without putting them in the chat', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.generateReport('tester') })
    await act(async () => {
      ws.emit({ type: 'report_generating' })
      ws.emit({ type: 'tool_start', name: 'query_data', label: 'Data opvragen' })
      ws.emit({ type: 'tool_end', name: 'query_data', output: '' })
      ws.emit({ type: 'tool_start', name: 'create_plot', label: 'Grafiek maken' })
    })
    expect(chat.reportProgress).toEqual({ steps: 2, label: 'Grafiek maken' })
    expect(chat.messages).toEqual([])
  })

  it('starts counting afresh for the next report', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.generateReport('tester') })
    await act(async () => { ws.emit({ type: 'tool_start', name: 'query_data', label: 'Data opvragen' }) })
    await act(async () => { ws.emit({ type: 'report_ready', spec: { titel: 'R' } }) })
    await act(async () => { chat.generateReport('tester') })
    expect(chat.reportProgress).toEqual({ steps: 0, label: null })
  })

  it('cancelling stops the server and frees the button at once', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.generateReport('tester') })
    await act(async () => { chat.cancelReport() })

    expect(ws.sent).toContainEqual({ action: 'stop' })
    expect(chat.reportBusy).toBe(false)
    expect(chat.reportSpec).toBeNull()
    expect(assistantMessages().filter(m => m.isError)).toEqual([])
  })

  it('bevestigt het annuleren met een melding (#405, UX N12)', async () => {
    await act(async () => { chat.generateReport('tester') })
    await act(async () => { chat.cancelReport() })
    expect(chat.toasts.map(t => t.message)).toEqual(['Rapport geannuleerd'])
  })

  it('ignores what the cancelled run still sends until the server confirms', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.generateReport('tester') })
    await act(async () => { chat.cancelReport() })
    await act(async () => {
      ws.emit({ type: 'tool_start', name: 'create_plot', label: 'Grafiek maken' })
      ws.emit({ type: 'report_ready', spec: { titel: 'te laat' } })
    })
    expect(chat.messages).toEqual([])
    expect(chat.reportSpec).toBeNull()

    await act(async () => { ws.emit({ type: 'report_cancelled' }) })
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'volgende vraag' })
    })
    expect(assistantMessages().map(m => m.content)).toEqual(['volgende vraag'])
  })

  it('a stop from elsewhere ends the wait without an error', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.generateReport('tester') })
    await act(async () => { ws.emit({ type: 'report_cancelled' }) })
    expect(chat.reportBusy).toBe(false)
    expect(assistantMessages()).toEqual([])
  })
})

// #417: een vraag tijdens het rapport zette de chat op bezig. Dat verborg de voortgang en de
// Annuleer-knop, en de server weigerde de vraag, zodat de chat tot na het rapport bezig bleef.
describe('useChat vraag tijdens een rapport (#417)', () => {
  it('weigert een vraag zolang het rapport loopt, zonder de chat op bezig te zetten', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.generateReport('tester') })
    let verstuurd
    await act(async () => { verstuurd = chat.send('Tussendoor?') })

    expect(verstuurd).toBe(false)
    expect(chat.busy).toBe(false)
    expect(chat.reportBusy).toBe(true)
    expect(ws.sent.filter(m => m.action === 'message')).toEqual([])
  })

  it('weigert ook een keuze op een verduidelijkingsvraag', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.generateReport('tester') })
    await act(async () => { chat.sendClarification('2023/24') })

    expect(chat.busy).toBe(false)
    expect(ws.sent.filter(m => m.action === 'clarification_choice')).toEqual([])
  })

  it('maakt de chat weer vrij als de server een vraag weigert', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.send('Tweede vraag') })
    expect(chat.busy).toBe(true)
    await act(async () => { ws.emit({ type: 'busy', message: 'Er loopt nog iets.' }) })

    expect(chat.busy).toBe(false)
    let verstuurd
    await act(async () => { verstuurd = chat.send('Derde vraag') })
    expect(verstuurd).toBe(true)
  })

  // Rapporten duren rond de vijf minuten (CH-10): de wachttijd mag ze niet op de grens afbreken.
  it('wacht ruim langer dan een rapport gewoonlijk duurt', () => {
    expect(REPORT_TIMEOUT_MS).toBeGreaterThanOrEqual(10 * 60 * 1000)
  })
})

// #599: na RUN_SLOW_S zegt de server dat de beurt traag is (run_slow). De chat onthoudt dat voor de
// lopende beurt, zodat de wachtregel blijft staan; de volgende vraag begint weer zonder.
describe('useChat trage beurt (#599)', () => {
  it('onthoudt een trage beurt tot de volgende vraag', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.send('Vergelijk alle mbo-sectoren over vijftien jaar') })
    expect(chat.slow).toBe(false)
    await act(async () => { ws.emit({ type: 'run_slow' }) })
    expect(chat.slow).toBe(true)
    expect(chat.toasts).toEqual([])

    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Klaar.' })
    })
    await act(async () => { chat.send('En in het hbo?') })
    expect(chat.slow).toBe(false)
  })

  it('begint ook een keuze op een verduidelijkingsvraag zonder', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.send('Hoeveel studenten?') })
    await act(async () => { ws.emit({ type: 'run_slow' }) })
    await act(async () => { ws.emit({ type: 'clarification', question: 'Welk jaar?', options: ['2023/24'] }) })
    await act(async () => { chat.sendClarification('2023/24') })
    expect(chat.slow).toBe(false)
  })

  it('negeert het signaal als er geen beurt loopt', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { ws.emit({ type: 'run_slow' }) })
    expect(chat.slow).toBe(false)
  })
})

describe('useChat tooltrace bij intrekken (#398)', () => {
  const stappen = ws => {
    ws.emit({ type: 'message_start' })
    ws.emit({ type: 'tool_start', name: 'search_catalog', label: 'Zoeken' })
    ws.emit({ type: 'tool_end', name: 'search_catalog', output: '' })
    ws.emit({ type: 'message_start' })
    ws.emit({ type: 'tool_start', name: 'get_duo_data', label: 'Data laden' })
    ws.emit({ type: 'tool_end', name: 'get_duo_data', output: '' })
  }

  it('houdt de stappen en markeert de ingetrokken tekst als vervangen', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      stappen(ws)
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'Het zijn er 99.' })
      ws.emit({ type: 'message_cancel' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'tool_start', name: 'compute_kpi', label: 'Rekenen' })
      ws.emit({ type: 'tool_end', name: 'compute_kpi', output: '' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'Het zijn er 36.201.' })
      ws.emit({ type: 'message_end', content: 'Het zijn er 36.201.' })
    })
    const [msg] = assistantMessages()
    expect(assistantMessages()).toHaveLength(1)
    expect(msg.tools.map(t => t.name)).toEqual(['search_catalog', 'get_duo_data', 'compute_kpi'])
    expect(msg.vervangen).toEqual([{ tekst: 'Het zijn er 99.', naStap: 2 }])
    expect(msg.content).toBe('Het zijn er 36.201.')
    expect(msg.done).toBe(true)
  })

  it('bewaart de reden van de controle bij de ingetrokken versie (CH-01)', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      stappen(ws)
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'Het zijn er 99.' })
      ws.emit({ type: 'message_cancel', reden: ['99 staat niet in de opgehaalde data.'] })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'Het zijn er 36.201.' })
      ws.emit({ type: 'message_end', content: 'Het zijn er 36.201.' })
    })
    const [msg] = assistantMessages()
    expect(msg.vervangen).toEqual([{ tekst: 'Het zijn er 99.', naStap: 2, reden: ['99 staat niet in de opgehaalde data.'] }])
  })

  it('houdt de stappen vóór een verduidelijkingsvraag', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      stappen(ws)
      ws.emit({ type: 'message_cancel' })
      ws.emit({ type: 'clarification', vraag: 'Welk jaar?', opties: ['2023', '2024'] })
    })
    const [trace, vraag] = assistantMessages()
    expect(trace.tools.map(t => t.name)).toEqual(['search_catalog', 'get_duo_data'])
    expect(trace.done).toBe(true)
    expect(vraag.clarification).toEqual(['2023', '2024'])
  })

  // #1111: a card from code (place or measure question) is written by no model; one the model asked for is.
  it('marks a clarification card from code as vast, and only that one', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'clarification', vraag: 'Over welke Utrecht gaat je vraag?', opties: ['Utrecht (stad)'], vast: true })
      ws.emit({ type: 'clarification', vraag: 'Welk jaar?', opties: ['2023'] })
    })
    const [uitCode, vanModel] = assistantMessages()
    expect(uitCode.vast).toBe(true)
    expect(vanModel).not.toHaveProperty('vast')
  })

  it('houdt de stappen vóór een fout, zonder de halve tekst', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      stappen(ws)
      ws.emit({ type: 'text_delta', content: 'Half' })
      ws.emit({ type: 'error', message: 'Er ging iets mis.' })
    })
    const [trace, fout] = assistantMessages()
    expect(trace.tools).toHaveLength(2)
    expect(trace.content).toBe('')
    expect(trace.done).toBe(true)
    expect(fout.isError).toBe(true)
  })

  it('laat geen lege kaart achter als er niets was', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_cancel' })
      ws.emit({ type: 'clarification', vraag: 'Welk jaar?', opties: ['2023'] })
    })
    expect(assistantMessages().map(m => m.content)).toEqual(['Welk jaar?'])
  })
})

describe('useChat zelfcorrectie (#412)', () => {
  it('zet de zelfcorrectie van de server bij de tussentekst in de redeneerkaart', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'ROC Mondriaan heeft zes vestigingen.' })
      ws.emit({ type: 'tool_start', name: 'get_rio_instelling', label: 'Instelling in RIO opgezocht' })
      ws.emit({ type: 'tool_end', name: 'get_rio_instelling', output: '' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'Het zijn er 30. Mijn tussenzin was onjuist.' })
      ws.emit({ type: 'message_end', content: 'Het zijn er 30.', tussentekst: ['Mijn tussenzin was onjuist.'] })
    })
    const [msg] = assistantMessages()
    expect(msg.content).toBe('Het zijn er 30.')
    expect(msg.tussentekst).toEqual(['ROC Mondriaan heeft zes vestigingen.', 'Mijn tussenzin was onjuist.'])
  })
})

describe('useChat deelantwoord', () => {
  it('markeert een deelantwoord, zodat er een herstelknop onder komt (#405, UX N10)', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Dit is een deelantwoord.', partial: true })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Volledig antwoord.' })
    })
    expect(assistantMessages().map(m => !!m.partial)).toEqual([true, false])
  })
})

describe('useChat stop', () => {
  it('marks an aborted answer as stopped and keeps its partial text', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'Half antwoord' })
      ws.emit({ type: 'message_end', aborted: true })
    })
    const [msg] = assistantMessages()
    expect(msg.content).toBe('Half antwoord')
    expect(msg.stopped).toBe(true)
    expect(msg.done).toBe(true)
  })

  it('marks an answer that hit the output limit as truncated', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Conclusie – niet beschikbaar in de', truncated: true })
    })
    expect(assistantMessages()[0].truncated).toBe(true)
  })

  it('keeps what the server check still found wrong on the answer', async () => {
    // #185, #187: a problem that survived the correction round stays visible.
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Toch 6.340.', controle: ['6.340 staat niet in de opgehaalde data.'] })
    })
    expect(assistantMessages()[0].controle).toEqual(['6.340 staat niet in de opgehaalde data.'])
  })

  // #416: the server derives the sources from the steps; an empty list still marks a new answer.
  it('keeps the sources of the answer, also an empty list, and nothing else', async () => {
    const ws = FakeWebSocket.last
    const bron = 'DUO · Ingeschrevenen hoger onderwijs, 2024/25 (p01hoinges)'
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Het zijn er 36.201.', bronnen: [bron] })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Dit antwoord is ingehouden.', bronnen: [] })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Oud antwoord.' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Kapot.', bronnen: 'DUO' })
    })
    expect(assistantMessages().map(m => m.bronnen)).toEqual([[bron], [], undefined, undefined])
  })

  // #621: next to the sources, the link per source line; anything but a plain object of strings is dropped.
  it('keeps the source links only as a plain object with string values', async () => {
    const ws = FakeWebSocket.last
    const bron = 'DUO · Ingeschrevenen hoger onderwijs, 2024/25 (p01hoinges)'
    const links = { [bron]: 'https://onderwijsdata.duo.nl/datasets/p01hoinges' }
    const kapot = [[links[bron]], links[bron], null, { [bron]: 42 }]
    await act(async () => {
      for (const bronlinks of [links, ...kapot, undefined]) {
        ws.emit({ type: 'message_start' })
        ws.emit({ type: 'message_end', content: 'Het zijn er 36.201.', bronnen: [bron], bronlinks })
      }
    })
    const berichten = assistantMessages()
    expect(berichten.map(m => m.bronlinks)).toEqual([links, undefined, undefined, undefined, undefined, undefined])
    expect(berichten.map(m => m.bronnen)).toEqual(Array(6).fill([bron]))
  })

  // #713: where an answer came from stays with it, so the conversation export can show it.
  it('keeps the manifest of an answer, and drops one without a model', async () => {
    const ws = FakeWebSocket.last
    const manifest = { model: 'azure_ai/claude-sonnet-5-5', model_naam: 'Claude Sonnet', app: '2.5.0', data_as_of: [] }
    await act(async () => {
      for (const m of [manifest, {}, 'kapot', undefined]) {
        ws.emit({ type: 'message_start' })
        ws.emit({ type: 'message_end', content: 'Het zijn er 36.201.', manifest: m })
      }
    })
    expect(assistantMessages().map(m => m.manifest)).toEqual([manifest, undefined, undefined, undefined])
  })

  it('drops the unchecked answer when the server withdraws it for a correction', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'In totaal 6.340.' })
      ws.emit({ type: 'message_cancel' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'In totaal 5.943.' })
    })
    expect(assistantMessages().map(m => m.content)).toEqual(['In totaal 5.943.'])
  })

  it('marks a final answer without any text as empty', async () => {
    // Live-audit 6: message_end without text left a silent, invisible turn.
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: '' })
    })
    expect(assistantMessages()[0]).toMatchObject({ empty: true, done: true })
  })

  it('does not mark a stopped answer without text as empty', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', aborted: true })
    })
    const [msg] = assistantMessages()
    expect(msg.stopped).toBe(true)
    expect(msg.empty).toBeUndefined()
  })

  it('does not mark a normal answer as stopped', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Klaar' })
    })
    expect(assistantMessages()[0].stopped).toBeFalsy()
  })
})

describe('useChat new conversation', () => {
  it('asks the server for a fresh session and holds messages until it confirms', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.startNewConversation() })
    expect(ws.sent).toContainEqual({ action: 'reset' })
    expect(chat.resetting).toBe(true)

    await act(async () => { chat.send('Welke afkorting noemde ik eerder?') })
    expect(ws.sent.filter(m => m.action === 'message')).toEqual([])

    await act(async () => { ws.emit({ type: 'reset_done' }) })
    expect(chat.resetting).toBe(false)
    await act(async () => { chat.send('Welke afkorting noemde ik eerder?') })
    expect(ws.sent.filter(m => m.action === 'message')).toHaveLength(1)
  })

  it('clears the visible messages', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'oud antwoord' })
    })
    await act(async () => { chat.startNewConversation() })
    expect(chat.messages).toEqual([])
  })

  // #337: "Nieuw gesprek" during a run refused the next question until the old run ended.
  it('sends a question right after a reset that interrupted a run', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.send('Hoeveel studenten heeft de HU?') })
    await act(async () => { ws.emit({ type: 'message_start' }) })
    await act(async () => { chat.startNewConversation() })
    await act(async () => { ws.emit({ type: 'reset_done' }) })
    expect(chat.busy).toBe(false)

    let sent
    await act(async () => { sent = chat.send('Hoeveel eerstejaars heeft de UU?') })
    expect(sent).toBe(true)
    expect(ws.sent.filter(m => m.action === 'message')).toHaveLength(2)
  })

  it('drops stream events of the old run that arrive before reset_done', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.send('Hoeveel studenten heeft de HU?') })
    await act(async () => { ws.emit({ type: 'message_start' }) })
    await act(async () => { chat.startNewConversation() })
    await act(async () => {
      ws.emit({ type: 'text_delta', content: 'oud' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'reset_done' })
    })
    expect(chat.messages).toEqual([])
  })

  // #761: opening a saved conversation is the other way out of a running conversation; the server stops the old
  // run only when it reads the history frame, and answers with history_data.
  const gesprekB = [{ role: 'user', content: 'Vraag in B' }, { role: 'assistant', content: 'Antwoord in B', done: true }]

  it('drops stream events of the old run that arrive while a saved conversation opens', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.send('Vraag in A') })
    await act(async () => { ws.emit({ type: 'message_start' }) })
    await act(async () => { chat.openConversation(gesprekB, 'b') })
    await act(async () => {
      ws.emit({ type: 'figure', figure: '{}' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'oud' })
      ws.emit({ type: 'history_data', data_keys: 2 })
    })
    expect(chat.messages).toEqual([])
    expect(ws.sent).toContainEqual(expect.objectContaining({ action: 'history', conv_id: 'b' }))
    let kan
    await act(async () => { kan = chat.checkReportStart() })
    expect(kan).toBe(true)
    expect(chat.historyDataKeys).toBe(2)
  })

  it('blocks the composer only until history_data when a conversation opens', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.openConversation(gesprekB, 'b') })
    expect(chat.resetting).toBe(true)
    await act(async () => { ws.emit({ type: 'history_data', data_keys: 0 }) })
    expect(chat.resetting).toBe(false)
    let sent
    await act(async () => { sent = chat.send('Vervolgvraag in B') })
    expect(sent).toBe(true)
  })

  it('does not wait for history_data that the server will not send without a conversation id', async () => {
    await act(async () => { chat.openConversation(gesprekB, null) })
    expect(chat.resetting).toBe(false)
  })
})

describe('useChat connection loss', () => {
  const drop = async (ws) => {
    await act(async () => {
      ws.readyState = 3
      ws.onclose({ code: 1006 })
    })
  }

  afterEach(() => vi.useRealTimers())

  it('ends a half-streamed answer visibly and accepts the next question after reconnecting', async () => {
    vi.useFakeTimers()
    const ws = FakeWebSocket.last
    await act(async () => {
      chat.send('Eerste vraag')
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'Half' })
    })
    await drop(ws)

    const [msg] = assistantMessages()
    expect(msg).toMatchObject({ content: 'Half', done: true, interrupted: true })
    expect(chat.busy).toBe(false)
    expect(chat.thinking).toBe(false)

    await act(async () => { vi.advanceTimersByTime(1000) })
    const reconnected = FakeWebSocket.last
    expect(reconnected).not.toBe(ws)
    await act(async () => { reconnected.onopen() })
    let accepted
    await act(async () => { accepted = chat.send('Tweede vraag') })
    expect(accepted).toBe(true)
    expect(reconnected.sent).toContainEqual({ action: 'message', content: 'Tweede vraag' })
  })

  it('tells the user when a question got no answer before the connection dropped', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.send('Vraag') })
    await drop(ws)
    const [msg] = assistantMessages()
    expect(msg.isError).toBe(true)
    expect(chat.busy).toBe(false)
  })

  it('also recovers when the answer to a clarification choice is cut off', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      chat.sendClarification('HBO')
      ws.emit({ type: 'message_start' })
    })
    await drop(ws)
    expect(chat.busy).toBe(false)
    expect(assistantMessages()[0].interrupted).toBe(true)
  })

  // #756: elke verbinding is een nieuwe serversessie; zonder de instellingen rekende die met het standaardmodel.
  it('stuurt de laatste instellingen opnieuw na een herverbinding', async () => {
    vi.useFakeTimers()
    const ws = FakeWebSocket.last
    await act(async () => { ws.onopen() })
    await act(async () => { chat.sendSettings({ model: 'azure_ai/claude-opus-5-5', instelling: 'HU' }) })
    await drop(ws)

    await act(async () => { vi.advanceTimersByTime(1000) })
    const reconnected = FakeWebSocket.last
    expect(reconnected).not.toBe(ws)
    await act(async () => { reconnected.onopen() })

    expect(reconnected.sent).toEqual([
      { action: 'settings', settings: { model: 'azure_ai/claude-opus-5-5', instelling: 'HU' } },
    ])
  })

  it('stuurt instellingen van vóór de eerste verbinding één keer', async () => {
    const ws = FakeWebSocket.last
    ws.readyState = 0
    await act(async () => { chat.sendSettings({ model: 'm' }) })
    expect(ws.sent).toEqual([])
    ws.readyState = FakeWebSocket.OPEN
    await act(async () => { ws.onopen() })
    expect(ws.sent).toEqual([{ action: 'settings', settings: { model: 'm' } }])
  })

  it('refuses to send while the connection is down', async () => {
    const ws = FakeWebSocket.last
    await drop(ws)
    let accepted
    await act(async () => { accepted = chat.send('Vraag') })
    expect(accepted).toBe(false)
    expect(chat.messages).toEqual([])
  })
})

// #1087: de stop tijdens een tool komt pas na de tool bij de gebruiker aan; tot dan zegt de knop "Stoppen…".
describe('useChat stop tijdens een tool (#1087)', () => {
  it('zet stopping bij de stop en haalt het weg als de run eindigt', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.send('Rekenvraag') })
    await act(async () => { ws.emit({ type: 'message_start' }) })
    expect(chat.stopping).toBe(false)

    await act(async () => { chat.stop() })
    expect(ws.sent).toContainEqual({ action: 'stop' })
    expect(chat.stopping).toBe(true)
    expect(chat.busy).toBe(true)

    await act(async () => { ws.emit({ type: 'message_end', aborted: true }) })
    expect(chat.busy).toBe(false)
    expect(chat.stopping).toBe(false)
  })

  it('sluit een stap die nog liep als gestopt, zodat hij niet blijft pulseren', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.send('Rekenvraag') })
    await act(async () => { ws.emit({ type: 'message_start' }) })
    await act(async () => { ws.emit({ type: 'tool_start', name: 'run_analysis', label: 'Analyse uitgevoerd' }) })
    await act(async () => { chat.stop() })
    await act(async () => { ws.emit({ type: 'message_end', aborted: true }) })

    const [msg] = assistantMessages()
    expect(msg.stopped).toBe(true)
    expect(msg.tools).toEqual([
      expect.objectContaining({ name: 'run_analysis', done: true, status: 'stopped', statusLabel: 'Gestopt' }),
    ])
  })

  it('laat een stap die klaar was zoals hij was', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.send('Rekenvraag') })
    await act(async () => { ws.emit({ type: 'message_start' }) })
    await act(async () => { ws.emit({ type: 'tool_start', name: 'query_data', label: 'Data gefilterd' }) })
    await act(async () => { ws.emit({ type: 'tool_end', name: 'query_data', output: '{}' }) })
    await act(async () => { ws.emit({ type: 'message_end', aborted: true }) })

    const [msg] = assistantMessages()
    expect(msg.tools[0].done).toBe(true)
    expect(msg.tools[0].status).toBeUndefined()
  })
})

describe('useChat busy refusal (#145)', () => {
  it('shows the notice, removes the refused question and hands it back as a draft', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { await Promise.resolve() })
    await act(async () => { chat.send('Tweede vraag') })
    expect(chat.messages.some(m => m.role === 'user' && m.content === 'Tweede vraag')).toBe(true)

    await act(async () => {
      ws.emit({ type: 'busy', message: 'Er loopt nog een antwoord. Stop dat eerst of wacht even.' })
    })

    expect(chat.messages.some(m => m.role === 'user')).toBe(false)
    expect(chat.rejectedDraft).toBe('Tweede vraag')
    expect(chat.toasts.map(t => t.message)).toContain('Er loopt nog een antwoord. Stop dat eerst of wacht even.')
    expect(chat.thinking).toBe(false)
  })

  it('does not hand back a question the server accepted', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.send('Eerste vraag') })
    await act(async () => { ws.emit({ type: 'message_start' }) })
    await act(async () => { ws.emit({ type: 'busy', message: 'x' }) })

    expect(chat.rejectedDraft).toBeNull()
    expect(chat.messages.some(m => m.role === 'user' && m.content === 'Eerste vraag')).toBe(true)
  })
})

describe('useChat reasoning steps (#76)', () => {
  it('keeps the tool steps of consecutive model rounds in one message', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'tool_start', name: 'search_catalog', label: 'Catalogus' })
      ws.emit({ type: 'tool_end', name: 'search_catalog' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'tool_start', name: 'get_duo_data', label: 'DUO' })
      ws.emit({ type: 'tool_end', name: 'get_duo_data', snippet: 'df = 1' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'Antwoord.' })
      ws.emit({ type: 'message_end', content: 'Antwoord.' })
    })
    const [msg, ...rest] = assistantMessages()
    expect(rest).toHaveLength(0)
    expect(msg.tools.map(t => t.name)).toEqual(['search_catalog', 'get_duo_data'])
    expect(msg.tools.every(t => t.done)).toBe(true)
    expect(msg.tools[1].snippet).toBe('df = 1')
    expect(msg.content).toBe('Antwoord.')
  })

  it('keeps text from a tool round out of the answer, in the same reasoning card (#393)', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'We need to capture the result. ' })
      ws.emit({ type: 'tool_start', name: 'run_analysis', label: 'Analyse' })
      ws.emit({ type: 'tool_end', name: 'run_analysis', output: '' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'Samenvatting' })
      ws.emit({ type: 'message_end', content: 'Samenvatting' })
    })
    const [antwoord, ...rest] = assistantMessages()
    expect(rest).toEqual([])
    expect(antwoord.content).toBe('Samenvatting')
    expect(antwoord.tussentekst).toEqual(['We need to capture the result. '])
    expect(antwoord.tools.map(t => t.name)).toEqual(['run_analysis'])
  })

  it('finishes the right step when the same tool runs twice', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'tool_start', name: 'query_data', label: 'Query' })
      ws.emit({ type: 'tool_start', name: 'query_data', label: 'Query' })
      ws.emit({ type: 'tool_end', name: 'query_data', snippet: 'eerste' })
    })
    expect(assistantMessages()[0].tools.map(t => [t.done, t.snippet ?? null])).toEqual([[true, 'eerste'], [false, null]])
  })

  it('keeps the outcome of a step, so an empty filter is not shown as a success (#386)', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'tool_start', name: 'query_data', label: 'Data gefilterd' })
      ws.emit({
        type: 'tool_end', name: 'query_data', status: 'empty',
        status_label: 'Filter leverde 0 rijen op', suggesties: { Niveau: ['Hbo', 'Wo'] },
      })
    })
    const [step] = assistantMessages()[0].tools
    expect(step).toMatchObject({ done: true, status: 'empty', statusLabel: 'Filter leverde 0 rijen op', suggesties: { Niveau: ['Hbo', 'Wo'] } })
  })

  // #640: a refused call on the scope boundary loaded nothing; the step follows the result.
  it('keeps a refused call on the scope boundary as such, not as data loaded', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'tool_start', name: 'get_cbs_data', label: 'CBS data opgehaald' })
      ws.emit({
        type: 'tool_end', name: 'get_cbs_data', status: 'buiten_scope',
        status_label: 'CBS-opvraag geweigerd (buiten scope)',
      })
    })
    const [step] = assistantMessages()[0].tools
    expect(step).toMatchObject({
      done: true, status: 'buiten_scope', statusLabel: 'CBS-opvraag geweigerd (buiten scope)', dataKey: null, exportKey: null,
    })
  })
})

describe('useChat question model', () => {
  it('records on each question the model it was sent with (#242)', async () => {
    await act(async () => { chat.sendSettings({ model: 'anthropic/claude-opus' }) })
    await act(async () => { chat.send('Hoeveel eerstejaars?') })
    await act(async () => { FakeWebSocket.last.emit({ type: 'message_end', content: 'Veel.' }) })
    await act(async () => { chat.sendSettings({ model: 'openai/gpt-oss-120b' }) })
    await act(async () => { chat.sendClarification('HBO') })
    const questions = chat.messages.filter(m => m.role === 'user')
    expect(questions.map(m => m.model)).toEqual(['anthropic/claude-opus', 'openai/gpt-oss-120b'])
  })
})

// #472: a reopened conversation gets its data keys back from the recipes the server saved.
describe('useChat heropend gesprek', () => {
  const restored = [
    { role: 'user', content: 'Hoeveel?' },
    { role: 'assistant', content: 'Zoveel.', tools: [{ name: 'query_data', exportKey: 'duo:x:0:ab' }] },
  ]

  it('stuurt het gesprek-id mee, zodat de server de data-keys van dit gesprek vindt', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { chat.sendHistory(restored, 'conv-a') })
    const [history] = ws.sent.filter(m => m.action === 'history')
    expect(history).toEqual({
      action: 'history',
      messages: [{ role: 'user', content: 'Hoeveel?' }, { role: 'assistant', content: 'Zoveel.' }],
      conv_id: 'conv-a',
    })
  })

  it('onthoudt hoeveel data-keys de server terugzette, tot het volgende gesprek', async () => {
    const ws = FakeWebSocket.last
    expect(chat.historyDataKeys).toBe(0)
    await act(async () => { ws.emit({ type: 'history_data', data_keys: 2 }) })
    expect(chat.historyDataKeys).toBe(2)
    await act(async () => { chat.startNewConversation() })
    expect(chat.historyDataKeys).toBe(0)
  })
})

// #510: honderden fragmenten per seconde werden evenzoveel renders; react-markdown
// parset dan telkens het hele groeiende antwoord.
describe('deltas per animation frame', () => {
  let raf
  let cancel
  let frame

  // De spy-restore staat in afterEach, zodat een mislukte assertion hem niet laat lekken.
  beforeEach(() => {
    frame = undefined
    raf = vi.spyOn(globalThis, 'requestAnimationFrame').mockImplementation(cb => { frame = cb; return 7 })
    cancel = vi.spyOn(globalThis, 'cancelAnimationFrame').mockImplementation(() => {})
  })
  afterEach(() => vi.restoreAllMocks())

  it('bundelt een reeks deltas tot één update en verliest niets', async () => {
    const ws = FakeWebSocket.last

    await act(async () => {
      ws.emit({ type: 'message_start' })
      for (let i = 0; i < 50; i++) ws.emit({ type: 'text_delta', content: `d${i} ` })
    })
    // Nog geen flush: geen render per fragment.
    expect(assistantMessages()[0].content).toBe('')

    await act(async () => { frame() })
    expect(assistantMessages()[0].content).toContain('d0 ')
    expect(assistantMessages()[0].content).toContain('d49 ')
    expect(raf).toHaveBeenCalledTimes(1)
  })

  it('loopt leeg vóór een tool_start, zodat de volgorde klopt', async () => {
    const ws = FakeWebSocket.last

    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'eerst de tekst' })
      ws.emit({ type: 'tool_start', name: 'query_data', label: 'Data gefilterd' })
    })

    const [msg] = assistantMessages()
    expect(msg.content).toBe('eerst de tekst')
    expect(msg.tools).toHaveLength(1)
  })

  it('clear() gooit de buffer weg en annuleert het geplande frame', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'hoort bij het oude gesprek' })
    })
    expect(raf).toHaveBeenCalledTimes(1)

    await act(async () => { chat.clear() })
    expect(cancel).toHaveBeenCalledWith(7)

    // Een laat frame brengt niets terug in het lege gesprek.
    await act(async () => { frame() })
    expect(chat.messages).toEqual([])
  })

  it('annuleert het geplande frame bij unmount', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'half' })
    })

    await act(async () => { root.unmount() })
    expect(cancel).toHaveBeenCalledWith(7)

    // De afterEach van dit bestand unmount de root nog eens: geef hem een verse.
    await mount()
  })

  it('zet de gebufferde tekst in het bericht als de verbinding wegvalt', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      chat.send('Vraag')
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'halve zin' })
    })
    expect(assistantMessages()[0].content).toBe('')

    await act(async () => {
      ws.readyState = 3
      ws.onclose({ code: 1006 })
    })

    expect(assistantMessages()[0].content).toBe('halve zin')
    expect(assistantMessages()[0].interrupted).toBe(true)
  })

  it('houdt de volgorde bij een message_end met tekst na gebufferde deltas', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: 'DU' })
      ws.emit({ type: 'message_end', content: 'DUO-cijfers' })
    })

    const [msg] = assistantMessages()
    expect(msg.content).toBe('DUO-cijfers')
    expect(msg.done).toBe(true)
    // De buffer is leeg: een laat frame voegt niets achter de definitieve tekst toe.
    await act(async () => { frame?.() })
    expect(assistantMessages()[0].content).toBe('DUO-cijfers')
  })
})

// #364: the server picks follow-up questions from the catalogue; the answer keeps them for its buttons.
describe('useChat vervolgvragen', () => {
  it('keeps the follow-up questions of message_end on the answer: only text, at most three', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({
        type: 'message_end',
        content: 'Het zijn er 36.201.',
        vervolgvragen: ['Welke instellingen groeien?', '', '  ', 3, null, 'Hoe zit het met het mbo?', 'Per provincie?', 'Te veel?'],
      })
    })
    expect(assistantMessages()[0].vervolgvragen).toEqual([
      'Welke instellingen groeien?', 'Hoe zit het met het mbo?', 'Per provincie?',
    ])
  })

  it('gives other messages none', async () => {
    const ws = FakeWebSocket.last
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'figure', label: 'Instroom', figure_json: '{}' })
      ws.emit({ type: 'message_end', content: 'Zonder vervolgvragen.' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Kapot.', vervolgvragen: 'Welke instellingen groeien?' })
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Leeg.', vervolgvragen: ['', 7] })
      ws.emit({ type: 'clarification', vraag: 'Welk jaar?', opties: ['2023', '2024'] })
    })
    expect(assistantMessages()).toHaveLength(5)
    expect(assistantMessages().map(m => m.vervolgvragen)).toEqual([undefined, undefined, undefined, undefined, undefined])
  })
})

// #1052: een toast-timer die na het verlaten van de hook afging, deed nog setToasts (na jsdom: "window is not defined").
describe('useChat toast-timers (#1052)', () => {
  afterEach(() => vi.useRealTimers())

  it('ruimt de timers van open toasts op bij unmount', async () => {
    vi.useFakeTimers()
    await act(async () => {
      chat.addToast('x')
      chat.addToast('y', 'warning', { duur: 8000 })
    })
    expect(vi.getTimerCount()).toBe(2)

    const fout = vi.spyOn(console, 'error').mockImplementation(() => {})
    await act(async () => { root.unmount() })
    expect(vi.getTimerCount()).toBe(0)
    vi.advanceTimersByTime(10000)
    expect(fout).not.toHaveBeenCalled()
    fout.mockRestore()

    // De afterEach van dit bestand unmount de root nog eens: geef hem een verse.
    await mount()
  })

  it('haalt de timer weg als de toast eerder wordt weggehaald, ook bij twee keer weg()', async () => {
    vi.useFakeTimers()
    let weg
    await act(async () => { weg = chat.addToast('x') })
    expect(vi.getTimerCount()).toBe(1)

    await act(async () => { weg() })
    expect(vi.getTimerCount()).toBe(0)
    expect(chat.toasts).toEqual([])

    await act(async () => { weg() })
    expect(vi.getTimerCount()).toBe(0)
    expect(chat.toasts).toEqual([])
  })

  it('sluit een toast na 4000 ms of na opties.duur', async () => {
    vi.useFakeTimers()
    await act(async () => {
      chat.addToast('kort')
      chat.addToast('lang', 'info', { duur: 6000 })
    })
    await act(async () => { vi.advanceTimersByTime(3999) })
    expect(chat.toasts.map(t => t.message)).toEqual(['kort', 'lang'])
    await act(async () => { vi.advanceTimersByTime(1) })
    expect(chat.toasts.map(t => t.message)).toEqual(['lang'])
    await act(async () => { vi.advanceTimersByTime(2000) })
    expect(chat.toasts).toEqual([])
    expect(vi.getTimerCount()).toBe(0)
  })

  it('zet geen timer bij duur: null', async () => {
    vi.useFakeTimers()
    await act(async () => { chat.addToast('blijft', 'info', { duur: null }) })
    expect(vi.getTimerCount()).toBe(0)
    await act(async () => { vi.advanceTimersByTime(10000) })
    expect(chat.toasts.map(t => t.message)).toEqual(['blijft'])
  })
})
