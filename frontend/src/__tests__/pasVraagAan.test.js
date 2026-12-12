// @vitest-environment jsdom
// #1584, door de hele chatpagina met de echte useChat: "Pas vraag aan" bij een eigen vraag zet die vraag in het
// invoerveld, met de focus en de cursor aan het eind, en verstuurt niets. Een ander concept in het veld gaat pas weg
// na een bevestiging; tijdens een antwoord, een rapport of in een vol gesprek staat de knop uit.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { FakeWebSocket } from './fakeWebSocket'

vi.mock('../api', async importOriginal => ({
  ...await importOriginal(),
  fetchWorkbooks: vi.fn().mockResolvedValue([]),
  putWorkbook: vi.fn().mockResolvedValue({}),
  deleteWorkbookApi: vi.fn().mockResolvedValue({}),
  fetchConversations: vi.fn().mockResolvedValue([]),
  putConversation: vi.fn().mockResolvedValue({}),
  renameConversationApi: vi.fn().mockResolvedValue({}),
  deleteConversationApi: vi.fn().mockResolvedValue({}),
  fetchSettingsConfig: vi.fn().mockResolvedValue({}),
}))
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

import ChatPage from '../pages/ChatPage'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }
window.matchMedia ??= q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

const VRAAG = 'Hoeveel eerstejaars had het hbo in 2024?'

let root
let container
let ws

beforeEach(() => {
  localStorage.clear()
  FakeWebSocket.reset()
  globalThis.WebSocket = FakeWebSocket
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
})

async function typ(textarea, waarde) {
  const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set
  await act(async () => {
    set.call(textarea, waarde)
    textarea.dispatchEvent(new Event('input', { bubbles: true }))
  })
}

async function enter(textarea) {
  await act(async () => {
    textarea.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
  })
}

const vragen = () => ws.sent.filter(m => m.action === 'message').map(m => m.content)
const veld = () => container.querySelector('textarea.chat-input')
const knop = () => container.querySelector('.message.user .pas-aan-btn')
const dialoog = () => document.querySelector('[role="alertdialog"]')
// Een klik met de muis of een tik zet de focus op de knop; click() in jsdom niet.
async function klik(el) {
  await act(async () => { el.focus(); el.click() })
}
const knopInDialoog = tekst => [...dialoog().querySelectorAll('button')].find(b => b.textContent === tekst)

// De chat met één gestelde en beantwoorde vraag.
async function chatMetVraag(props = {}) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(ChatPage, { settings: {}, user: 'gast', ...props })) })
  ws = FakeWebSocket.last
  await act(async () => { ws.open() })
  await typ(veld(), VRAAG)
  await enter(veld())
  await act(async () => {
    ws.emit({ type: 'message_start' })
    ws.emit({ type: 'message_end', content: 'Het hbo had veel eerstejaars.', bronnen: [] })
  })
}

describe('"Pas vraag aan" bij een eigen vraag (#1584)', () => {
  it('staat naast "Vraag opnieuw sturen", met een naam voor een schermlezer', async () => {
    await chatMetVraag()
    const rij = container.querySelector('.message.user')
    const opnieuw = rij.querySelector('.resend-btn')
    expect(opnieuw.getAttribute('aria-label')).toBe('Vraag opnieuw sturen')
    expect(knop().getAttribute('aria-label')).toBe('Pas vraag aan')
    expect(knop().parentElement).toBe(opnieuw.parentElement)
    expect(knop().disabled).toBe(false)
  })

  it('zet de vraag in een leeg veld, met de focus en de cursor aan het eind, en verstuurt niets', async () => {
    await chatMetVraag()
    expect(veld().value).toBe('')
    const verstuurd = ws.sent.length

    await klik(knop())

    expect(veld().value).toBe(VRAAG)
    expect(document.activeElement).toBe(veld())
    expect(veld().selectionStart).toBe(VRAAG.length)
    expect(veld().selectionEnd).toBe(VRAAG.length)
    expect(dialoog()).toBeNull()
    expect(ws.sent.length).toBe(verstuurd)
    expect(vragen()).toEqual([VRAAG])
  })

  it('vraagt niets als dezelfde vraag al in het veld staat', async () => {
    await chatMetVraag()
    await typ(veld(), VRAAG)

    await klik(knop())

    expect(dialoog()).toBeNull()
    expect(veld().value).toBe(VRAAG)
  })

  it('vraagt eerst bevestiging bij een ander concept; "Annuleren" laat het concept staan', async () => {
    await chatMetVraag()
    await typ(veld(), 'Mijn half getypte vraag')

    await klik(knop())

    const d = dialoog()
    expect(d).not.toBeNull()
    expect(d.getAttribute('aria-modal')).toBe('true')
    expect(d.contains(document.activeElement)).toBe(true)
    expect(veld().value).toBe('Mijn half getypte vraag')

    await klik(knopInDialoog('Annuleren'))

    expect(dialoog()).toBeNull()
    expect(veld().value).toBe('Mijn half getypte vraag')
    expect(document.activeElement).toBe(knop())
    expect(vragen()).toEqual([VRAAG])
  })

  it('Escape in de bevestiging laat het concept ook staan', async () => {
    await chatMetVraag()
    await typ(veld(), 'Mijn half getypte vraag')
    await klik(knop())

    await act(async () => {
      document.activeElement.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    })

    expect(dialoog()).toBeNull()
    expect(veld().value).toBe('Mijn half getypte vraag')
  })

  it('na "Vervangen" staat de vraag in het veld, met de focus erop, en is er niets verstuurd', async () => {
    await chatMetVraag()
    await typ(veld(), 'Mijn half getypte vraag')
    await klik(knop())

    await klik(knopInDialoog('Vervangen'))

    expect(dialoog()).toBeNull()
    expect(veld().value).toBe(VRAAG)
    expect(document.activeElement).toBe(veld())
    expect(veld().selectionStart).toBe(VRAAG.length)
    expect(vragen()).toEqual([VRAAG])
  })

  it('staat uit terwijl een antwoord loopt, en houdt dan zijn plek in de rij', async () => {
    await chatMetVraag()
    await typ(veld(), 'Tweede vraag')
    await enter(veld())
    await act(async () => { ws.emit({ type: 'message_start' }) })

    const knoppen = container.querySelectorAll('.message.user .pas-aan-btn')
    expect(knoppen.length).toBe(2)
    for (const k of knoppen) expect(k.disabled).toBe(true)

    await act(async () => { ws.emit({ type: 'message_end', content: 'Klaar.', bronnen: [] }) })
    for (const k of container.querySelectorAll('.message.user .pas-aan-btn')) expect(k.disabled).toBe(false)
  })

  it('staat uit terwijl een rapport wordt gemaakt', async () => {
    await chatMetVraag()
    await act(async () => { ws.emit({ type: 'report_generating' }) })

    expect(knop()).not.toBeNull()
    expect(knop().disabled).toBe(true)
  })

  it('staat uit in een vol gesprek', async () => {
    await chatMetVraag({ maxChatTurns: 1 })

    expect(knop()).not.toBeNull()
    expect(knop().disabled).toBe(true)
  })
})
