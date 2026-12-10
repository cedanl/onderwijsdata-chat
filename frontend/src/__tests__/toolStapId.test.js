// @vitest-environment jsdom
// #1489: twee aanroepen van dezelfde tool lopen tegelijk en eindigen in omgekeerde volgorde. Het einde vindt zijn eigen
// begin via het id van de aanroep, zodat elke stap haar eigen snippet, key en status houdt: live, in het bewijs en na
// heropenen van het gesprek.
import { describe, it, expect, afterEach } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { useChat } from '../hooks/useChat'
import { conversationMessages } from '../conversationStore'
import { bewijs } from '../bewijsJson'
import { endStep } from '../toolSteps'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

class FakeWebSocket {
  static OPEN = 1
  static last = null
  constructor() {
    this.readyState = FakeWebSocket.OPEN
    FakeWebSocket.last = this
  }
  send() {}
  close() {}
  emit(event) { this.onmessage({ data: JSON.stringify(event) }) }
}

const INGESCHREVEN = { maat: 'ingeschreven_personen_ho', schooljaren: ['2024/25'] }
const EERSTEJAARS = { maat: 'eerstejaars_ho', schooljaren: ['2024/25'] }
const SNIPPET_INGESCHREVEN = 'df = maat("ingeschreven_personen_ho")\ndf["AANTAL_INGESCHREVENEN"].sum()'
const SNIPPET_EERSTEJAARS = 'df = maat("eerstejaars_ho")\ndf["AANTAL_EERSTEJAARS"].sum()'

// Begin a, begin b, einde b, einde a: de volgorde van twee parallelle aanroepen die het model in één ronde vroeg.
const OMGEKEERD = [
  { type: 'message_start' },
  { type: 'tool_start', id: 'call_a', name: 'get_maat', label: 'Vaste maat opgehaald', input: INGESCHREVEN },
  { type: 'tool_start', id: 'call_b', name: 'get_maat', label: 'Vaste maat opgehaald', input: EERSTEJAARS },
  {
    type: 'tool_end', id: 'call_b', name: 'get_maat', output: '', snippet: SNIPPET_EERSTEJAARS,
    data_key: 'duo:eerstejaars:b', export_key: 'duo:eerstejaars:b', status: 'empty', status_label: 'Geen rijen',
  },
  {
    type: 'tool_end', id: 'call_a', name: 'get_maat', output: '', snippet: SNIPPET_INGESCHREVEN,
    data_key: 'duo:ingeschreven:a', export_key: 'duo:ingeschreven:a',
  },
  { type: 'message_end', content: 'De HU had 38.000 ingeschreven personen.', bronnen: ['DUO p01hoinges'] },
]

let root
afterEach(() => act(() => root.unmount()))

async function speel(events) {
  globalThis.WebSocket = FakeWebSocket
  let chat
  function Harness() {
    chat = useChat()
    return null
  }
  root = createRoot(document.createElement('div'))
  await act(async () => { root.render(createElement(Harness)) })
  await act(async () => { for (const ev of events) FakeWebSocket.last.emit(ev) })
  return chat.messages.find(m => m.role === 'assistant')
}

function verwachtEigenStappen(tools) {
  const [a, b] = tools
  expect(a).toMatchObject({
    id: 'call_a', arguments: INGESCHREVEN, done: true, snippet: SNIPPET_INGESCHREVEN,
    dataKey: 'duo:ingeschreven:a', exportKey: 'duo:ingeschreven:a',
  })
  expect(a.status).toBeUndefined()
  expect(b).toMatchObject({
    id: 'call_b', arguments: EERSTEJAARS, done: true, snippet: SNIPPET_EERSTEJAARS,
    dataKey: 'duo:eerstejaars:b', exportKey: 'duo:eerstejaars:b', status: 'empty', statusLabel: 'Geen rijen',
  })
}

describe('stappen koppelen op het id van de aanroep (#1489)', () => {
  it('geeft elke stap haar eigen snippet, keys en status als de einden omgekeerd binnenkomen', async () => {
    const msg = await speel(OMGEKEERD)
    verwachtEigenStappen(msg.tools)
  })

  it('zet in het bewijs de snippet van de ingeschreven personen bij die stap', async () => {
    const msg = await speel(OMGEKEERD)
    const stap = bewijs(msg).toolstappen.find(s => s.arguments?.maat === 'ingeschreven_personen_ho')
    expect(stap.snippet).toContain('AANTAL_INGESCHREVENEN')
    expect(stap.snippet).not.toContain('AANTAL_EERSTEJAARS')
  })

  it('houdt de koppeling na bewaren en heropenen van het gesprek', async () => {
    const live = await speel(OMGEKEERD)
    const heropend = conversationMessages({ messages: JSON.stringify([{ role: 'user', content: 'Hoeveel?' }, live]) })
    verwachtEigenStappen(heropend[1].tools)
    expect(bewijs(heropend[1])).toEqual(bewijs(live))
  })

  it('sluit een einde zonder id op de oude regel: de eerste open stap met die naam', async () => {
    const msg = await speel([
      { type: 'message_start' },
      { type: 'tool_start', name: 'kruiscontrole', label: 'Ter controle' },
      { type: 'tool_start', name: 'kruiscontrole', label: 'Ter controle' },
      { type: 'tool_end', name: 'kruiscontrole', snippet: 'eerste' },
      { type: 'message_end', content: 'x' },
    ])
    expect(msg.tools.map(t => [t.done, t.snippet ?? null])).toEqual([[true, 'eerste'], [false, null]])
    expect(msg.tools[0]).not.toHaveProperty('id')
  })
})

describe('endStep (#1489)', () => {
  const open = (id, name = 'get_maat') => ({ name, done: false, ...(id && { id }) })

  it('sluit de open stap met hetzelfde id, ook als er een eerdere open stap met die naam is', () => {
    const tools = endStep([open('a'), open('b')], { id: 'b', name: 'get_maat', snippet: 's' })
    expect(tools.map(t => t.done)).toEqual([false, true])
  })

  it('sluit bij een herhaald id (een stap van code) de eerste open stap met dat id', () => {
    const tools = endStep([{ ...open('code-get_maat'), done: true }, open('code-get_maat'), open('code-get_maat')],
      { id: 'code-get_maat', name: 'get_maat' })
    expect(tools.map(t => t.done)).toEqual([true, true, false])
  })

  it('valt terug op de naam als geen open stap dat id draagt (een bewaard begin van vóór #1489)', () => {
    const tools = endStep([open(null), open(null)], { id: 'a', name: 'get_maat' })
    expect(tools.map(t => t.done)).toEqual([true, false])
  })
})
