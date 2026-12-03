// @vitest-environment jsdom
// #1354: na "maak er een visualisatie van", twee keer achter elkaar, stond er een leeg antwoord met `interrupted` in
// het gesprek: geen tekst, geen grafiek, geen stap. Live toonde de bubbel de regel, maar na herladen of heropenen viel
// het bericht weg (restorableMessages), en daarmee de enige weg terug: "Probeer opnieuw".
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'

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
vi.mock('react-plotly.js', () => ({ default: () => null }))
vi.mock('react-markdown', () => ({ default: ({ children }) => children }))

const chat = vi.hoisted(() => ({ messages: [], busy: false, send: null, sendSettings: null }))
vi.mock('../hooks/useChat', () => ({
  useChat: () => ({
    messages: chat.messages, busy: chat.busy, rejectedDraft: null, clearRejectedDraft: () => {},
    thinking: false, connected: true, resetting: false, historyDataKeys: 0, toasts: [], reportBusy: false,
    reportProgress: { steps: 0, label: null }, reportSpec: null, send: chat.send, sendClarification: vi.fn(),
    sendSettings: chat.sendSettings, sendHistory: vi.fn(), stop: vi.fn(), generateReport: vi.fn(), cancelReport: vi.fn(),
    clearReport: vi.fn(), clear: vi.fn(), startNewConversation: vi.fn(), addToast: () => {},
  }),
}))

import ChatPage, { Message } from '../pages/ChatPage'
import { STORAGE_TOKEN } from '../constants'
import { loadCurrentChat, persistCurrentChat, restorableMessages } from '../conversationStore'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }
window.matchMedia ??= q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

const MELDING = 'Verbinding verbroken — antwoord onvolledig'
const VRAAG = 'maak er een visualisatie van'
const vraag = { id: 1, role: 'user', content: VRAAG, done: true }
// Wat endInterruptedTurn achterlaat als de verbinding wegviel vóór er iets stond.
const LEEG_AFGEBROKEN = { id: 2, role: 'assistant', content: '', tools: [], done: true, interrupted: true }

let root
let container

afterEach(async () => {
  if (root) await act(async () => root.unmount())
  container?.remove()
  root = null
})

async function render(element) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(element) })
}

const probeerOpnieuw = () => [...container.querySelectorAll('button')].filter(b => b.textContent === 'Probeer opnieuw')

describe('Message: een leeg afgebroken antwoord (#1354)', () => {
  it('staat in beeld als bubbel met de regel en één knop "Probeer opnieuw"', async () => {
    const herhaal = vi.fn()
    await render(createElement(Message, { msg: LEEG_AFGEBROKEN, onSend: vi.fn(), busy: false, herhaal }))
    const bubbel = container.querySelector('.message-bubble-assistant')
    expect(bubbel).not.toBeNull()
    expect(bubbel.textContent).toContain(MELDING)
    expect(probeerOpnieuw()).toHaveLength(1)
    await act(async () => { probeerOpnieuw()[0].click() })
    expect(herhaal).toHaveBeenCalledTimes(1)
  })
})

describe('ChatPage: "Probeer opnieuw" onder een leeg afgebroken antwoord (#1354)', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem(STORAGE_TOKEN, 'tok')
    chat.busy = false
    chat.send = vi.fn(() => true)
    chat.sendSettings = vi.fn()
  })

  it('stuurt de vraag ervoor opnieuw, zonder ander model', async () => {
    chat.messages = [vraag, LEEG_AFGEBROKEN]
    await render(createElement(ChatPage, { user: 'tester' }))
    // Verbonden: de regel zegt dat de verbinding terug is (#617), met dezelfde knop.
    expect(container.textContent).toContain('Antwoord afgebroken — de verbinding is terug')
    chat.sendSettings.mockClear()
    await act(async () => { probeerOpnieuw()[0].click() })
    expect(chat.send).toHaveBeenCalledTimes(1)
    expect(chat.send).toHaveBeenCalledWith(VRAAG)
    expect(chat.sendSettings).not.toHaveBeenCalled()
  })
})

describe('restorableMessages: een leeg afgebroken antwoord blijft na herladen (#1354)', () => {
  it('houdt een leeg antwoord met interrupted', () => {
    const [, antwoord] = restorableMessages([vraag, LEEG_AFGEBROKEN])
    expect(antwoord).toMatchObject({ id: 2, content: '', done: true, interrupted: true })
  })

  it('brengt een leeg antwoord dat nog liep terug als afgebroken', () => {
    const [, antwoord] = restorableMessages([vraag, { id: 2, role: 'assistant', content: '', tools: [], done: false }])
    expect(antwoord).toMatchObject({ id: 2, content: '', done: true, interrupted: true })
  })

  it('houdt een leeg afgerond antwoord, met zijn regel "Geen antwoord ontvangen"', () => {
    const leeg = { id: 2, role: 'assistant', content: '', tools: [], done: true, empty: true }
    expect(restorableMessages([vraag, leeg])).toEqual([vraag, leeg])
  })

  it('komt na herladen terug met de regel en de knop', async () => {
    localStorage.clear()
    localStorage.setItem(STORAGE_TOKEN, 'tok')
    persistCurrentChat('conv-1354', [vraag, LEEG_AFGEBROKEN])
    const { messages } = loadCurrentChat()
    expect(messages).toHaveLength(2)
    await render(createElement(Message, { msg: messages[1], onSend: vi.fn(), busy: false, herhaal: vi.fn() }))
    expect(container.textContent).toContain(MELDING)
    expect(probeerOpnieuw()).toHaveLength(1)
  })

  it('laat een oud record zonder done en zonder inhoud weg, zoals voorheen', () => {
    expect(restorableMessages([vraag, { role: 'assistant', content: '' }])).toEqual([vraag])
  })
})
