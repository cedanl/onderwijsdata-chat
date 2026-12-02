// @vitest-environment jsdom
// #1276, door de hele chatpagina met de echte useChat: "Wijkt af van je eigen cijfer?" onder een heropend gesprek. De
// server zet na het history-frame de hoofdgetallen terug uit zijn eigen bewijs en meldt hun ids (`hoofdgetallen`). Kent
// hij het getal, dan werkt de knop zoals in een levend gesprek; kent hij het niet (een antwoord van vóór #1276), dan staat
// de knop uit met de reden en "Vraag opnieuw stellen", en gaat er nooit een eigen getal weg dat op een fout uitloopt.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { FakeWebSocket } from './fakeWebSocket'
import { persistCurrentChat } from '../conversationStore'
import { EIGEN_GETAL_WEG } from '../eigenGetal'

const api = vi.hoisted(() => ({
  fetchWorkbooks: vi.fn().mockResolvedValue([]),
  putWorkbook: vi.fn().mockResolvedValue({}),
  deleteWorkbookApi: vi.fn().mockResolvedValue({}),
  fetchConversations: vi.fn().mockResolvedValue([]),
  putConversation: vi.fn().mockResolvedValue({}),
  renameConversationApi: vi.fn().mockResolvedValue({}),
  deleteConversationApi: vi.fn().mockResolvedValue({}),
  fetchSettingsConfig: vi.fn().mockResolvedValue({}),
}))
vi.mock('../api', async importOriginal => ({ ...await importOriginal(), ...api }))
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

import ChatPage from '../pages/ChatPage'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }
window.matchMedia ??= q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

const VRAAG = 'Hoeveel mbo-studenten waren er in 2024/25?'
const KEY = 'duo:mbo-studenten:2024'
const GESPREK = [
  { id: 1, role: 'user', content: VRAAG, done: true },
  { id: 2, role: 'assistant', content: 'In 2024/25 waren er 474.963 mbo-studenten.', done: true, bronnen: [], hoofdgetal: { id: KEY, waarde: 474963 } },
]
const KNOP = 'Wijkt af van je eigen cijfer?'

let root
let container

beforeEach(() => {
  localStorage.clear()
  FakeWebSocket.reset()
  globalThis.WebSocket = FakeWebSocket
})

afterEach(async () => {
  if (root) await act(async () => root.unmount())
  container?.remove()
  root = null
})

async function heropen() {
  persistCurrentChat('conv-a', GESPREK)
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(ChatPage, { settings: {}, user: 'gast' })) })
  const ws = FakeWebSocket.last
  await act(async () => { ws.open() })
  return ws
}

const knop = naam => [...container.querySelectorAll('button')].find(b => b.textContent.trim() === naam)
const klik = el => act(async () => el.click())
const eigenGetallen = ws => ws.sent.filter(m => m.action === 'eigen_getal')

async function typ(veld, waarde) {
  const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set
  await act(async () => {
    set.call(veld, waarde)
    veld.dispatchEvent(new Event('input', { bubbles: true }))
  })
}

describe('"Wijkt af van je eigen cijfer?" na heropenen (#1276)', () => {
  it('stuurt het gesprek terug en wacht met de knop tot de server zegt welke getallen hij kent', async () => {
    const ws = await heropen()
    expect(ws.sent.filter(m => m.action === 'history')).toHaveLength(1)
    expect(knop(KNOP).disabled).toBe(true)
    expect(container.textContent).not.toContain(EIGEN_GETAL_WEG)
  })

  it('werkt als de server het hoofdgetal terugzette: het eigen getal gaat weg met het id van het antwoord', async () => {
    const ws = await heropen()
    await act(async () => { ws.emit({ type: 'hoofdgetallen', ids: [KEY] }) })

    expect(knop(KNOP).disabled).toBe(false)
    await klik(knop(KNOP))
    await typ(container.querySelector('.eigen-getal-veld'), '475.460')
    await klik(knop('Vergelijk'))
    expect(eigenGetallen(ws)).toEqual([{ action: 'eigen_getal', id: KEY, getal: '475.460' }])

    await act(async () => {
      ws.emit({ type: 'verschilverklaring', id: KEY, content: '**Verschil met je eigen cijfer:** je eigen getal 475.460 …', stap: { name: 'verschilverklaring' } })
    })
    expect(container.textContent).toContain('je eigen getal 475.460')
    expect(container.querySelector('.toast')).toBeNull()
  })

  it('staat uit met de reden en "Vraag opnieuw stellen" als de server het getal niet kent; nooit een eigen getal', async () => {
    const ws = await heropen()
    await act(async () => { ws.emit({ type: 'hoofdgetallen', ids: [] }) })

    const uit = knop(KNOP)
    expect(uit.disabled).toBe(true)
    const reden = document.getElementById(uit.getAttribute('aria-describedby'))
    expect(reden.textContent).toBe(EIGEN_GETAL_WEG)
    await klik(uit)
    expect(container.querySelector('.eigen-getal-veld')).toBeNull()
    expect(eigenGetallen(ws)).toEqual([])

    await klik(knop('Vraag opnieuw stellen'))
    expect(ws.sent.filter(m => m.action === 'message').map(m => m.content)).toEqual([VRAAG])
  })

  it('kent een nieuw antwoord met hoofdgetal meteen, ook na het frame', async () => {
    const ws = await heropen()
    await act(async () => { ws.emit({ type: 'hoofdgetallen', ids: [] }) })
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'In 2023/24 waren er 470.000.', bronnen: [], hoofdgetal: { id: 'k:nieuw', waarde: 470000 } })
    })

    const knoppen = [...container.querySelectorAll('button')].filter(b => b.textContent.trim() === KNOP)
    expect(knoppen.map(b => b.disabled)).toEqual([true, false])
  })
})
