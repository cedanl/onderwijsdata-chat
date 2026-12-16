// @vitest-environment jsdom
// #1654: een schermlezer hoorde na het versturen van een vraag 12-30 s niets. De live-regio van de chat zegt nu binnen
// 2 s "Antwoord wordt gemaakt…" en herhaalt dat rustig (hooguit eens per 10 s), zonder stapnamen, tellers of tekst
// van het antwoord in wording. Na afloop leest dezelfde regio het antwoord voor, zoals eerder.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'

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

const chat = vi.hoisted(() => ({ messages: [], busy: false }))
vi.mock('../hooks/useChat', () => ({
  useChat: () => ({
    messages: chat.messages, busy: chat.busy, rejectedDraft: null, clearRejectedDraft: () => {}, thinking: false,
    connected: true, resetting: false, historyDataKeys: 0, toasts: [], reportBusy: false, reportProgress: null,
    reportSpec: null, send: vi.fn(() => true), sendClarification: vi.fn(), sendSettings: vi.fn(), sendHistory: vi.fn(),
    stop: vi.fn(), generateReport: vi.fn(), cancelReport: vi.fn(), clearReport: vi.fn(), clear: vi.fn(),
    startNewConversation: vi.fn(), addToast: vi.fn(),
  }),
}))

import ChatPage from '../pages/ChatPage'
import { useVoortgangsmelding, VOORTGANG_START, VOORTGANG_HERHALINGEN, HERHAAL_MS } from '../hooks/useVoortgangsmelding'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }
window.matchMedia ??= q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

let root
let container

async function render(element) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(element) })
}

const herrender = async () => { await act(async () => { root.render(createElement(ChatPage, { settings: {}, user: 'gast' })) }) }
const regio = () => container.querySelector('.sr-only[aria-live="polite"]')
const wacht = async ms => { await act(async () => { await vi.advanceTimersByTimeAsync(ms) }) }

const vraag = { id: 1, role: 'user', content: 'Hoeveel mbo-studenten zijn er?', done: true }
const bezig = (extra = {}) => ({ id: 2, role: 'assistant', content: '', tools: [], done: false, ...extra })

// Alle teksten die de regio achter elkaar kreeg (een schermlezer leest elke wijziging voor).
function volg(el) {
  const teksten = []
  const obs = new MutationObserver(() => {
    const t = el.textContent
    if (t !== teksten.at(-1)) teksten.push(t)
  })
  obs.observe(el, { childList: true, characterData: true, subtree: true })
  return { teksten, stop: () => obs.disconnect() }
}

beforeEach(() => {
  localStorage.clear()
  chat.messages = []
  chat.busy = false
  vi.useFakeTimers()
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  vi.useRealTimers()
})

describe('voortgangsmelding in de live-regio van de chat (#1654)', () => {
  it('meldt binnen 2 s nadat een antwoord begint "Antwoord wordt gemaakt…", in de regio die er al stond', async () => {
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    const el = regio()
    expect(el.textContent).toBe('')

    chat.messages = [vraag, bezig()]
    chat.busy = true
    await herrender()
    await wacht(2000)
    expect(regio()).toBe(el)
    expect(el.textContent).toBe(VOORTGANG_START)
    expect(VOORTGANG_START).toBe('Antwoord wordt gemaakt…')
  })

  it('geeft over 30 s hooguit 4 meldingen, zonder stapnaam, teller of tekstdelta', async () => {
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    const el = regio()
    const { teksten, stop } = volg(el)

    chat.messages = [vraag, bezig()]
    chat.busy = true
    await herrender()
    // Stappen en tekstdelta's komen binnen terwijl de klok tikt.
    for (let s = 1; s <= 30; s++) {
      await wacht(1000)
      if (s === 3) chat.messages = [vraag, bezig({ tools: [{ name: 'get_duo', label: 'DUO-data ophalen', done: false }] })]
      if (s === 12) chat.messages = [vraag, bezig({ tools: [{ name: 'get_duo', label: 'DUO-data ophalen', done: true }, { name: 'get_cbs', label: 'CBS-tabel laden', done: false }] })]
      if (s >= 25) chat.messages = [vraag, bezig({ content: `Er zijn ${s} duizend`, tools: [{ name: 'get_cbs', label: 'CBS-tabel laden', done: true }] })]
      await herrender()
    }
    stop()

    expect(teksten.length).toBeGreaterThanOrEqual(2)
    expect(teksten.length).toBeLessThanOrEqual(4)
    expect(teksten[0]).toBe(VOORTGANG_START)
    for (const t of teksten) {
      expect([VOORTGANG_START, ...VOORTGANG_HERHALINGEN]).toContain(t)
      expect(t).not.toMatch(/DUO-data|CBS-tabel|stap|duizend|\d/)
    }
    // Twee meldingen na elkaar zijn nooit gelijk: dezelfde tekst nog eens wordt niet voorgelezen.
    for (let i = 1; i < teksten.length; i++) expect(teksten[i]).not.toBe(teksten[i - 1])
  })

  it('een korte run krijgt alleen de beginmelding; daarna leest de regio het antwoord voor', async () => {
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    const el = regio()
    const { teksten, stop } = volg(el)

    chat.messages = [vraag, bezig()]
    chat.busy = true
    await herrender()
    await wacht(HERHAAL_MS - 2000)
    chat.messages = [vraag, { id: 2, role: 'assistant', content: 'Er zijn **500.000** mbo-studenten.', tools: [], done: true }]
    chat.busy = false
    await herrender()
    await wacht(HERHAAL_MS * 3)
    stop()

    expect(teksten).toEqual([VOORTGANG_START, 'Er zijn 500.000 mbo-studenten.'])
    expect(regio()).toBe(el)
  })

  it('blijft stil bij een gesprek zonder lopend antwoord, ook na lange tijd', async () => {
    chat.messages = [vraag, { id: 2, role: 'assistant', content: 'Klaar.', tools: [], done: true }]
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    const { teksten, stop } = volg(regio())
    await wacht(HERHAAL_MS * 4)
    stop()
    expect(teksten).toEqual([])
  })

  it('de klok van de voortgangsbalk blijft een timer en zegt niets', async () => {
    chat.messages = [vraag, bezig({ tools: [{ name: 'get_duo', label: 'DUO-data ophalen', done: false }] })]
    chat.busy = true
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    await wacht(3000)
    const timer = container.querySelector('[role="timer"]')
    expect(timer).not.toBeNull()
    expect(timer.closest('[aria-live]')).toBeNull()
    expect(timer.getAttribute('aria-live')).toBeNull()
  })
})

describe('useVoortgangsmelding', () => {
  function Proef({ busy }) {
    return createElement('p', null, useVoortgangsmelding(busy))
  }
  const tekst = () => container.querySelector('p').textContent

  it('zet de tekst pas na het mounten, wisselt de herhaling af en leegt bij afloop', async () => {
    await render(createElement(Proef, { busy: true }))
    expect(tekst()).toBe('')
    await wacht(2000)
    expect(tekst()).toBe(VOORTGANG_START)
    await wacht(HERHAAL_MS)
    expect(tekst()).toBe(VOORTGANG_HERHALINGEN[0])
    await wacht(HERHAAL_MS)
    expect(tekst()).toBe(VOORTGANG_HERHALINGEN[1])
    await wacht(HERHAAL_MS)
    expect(tekst()).toBe(VOORTGANG_HERHALINGEN[0])
    await act(async () => { root.render(createElement(Proef, { busy: false })) })
    expect(tekst()).toBe('')
    await wacht(HERHAAL_MS * 2)
    expect(tekst()).toBe('')
  })

  it('begint opnieuw met de beginmelding bij een volgende vraag', async () => {
    await render(createElement(Proef, { busy: true }))
    await wacht(HERHAAL_MS + 2000)
    await act(async () => { root.render(createElement(Proef, { busy: false })) })
    await act(async () => { root.render(createElement(Proef, { busy: true })) })
    expect(tekst()).toBe('')
    await wacht(2000)
    expect(tekst()).toBe(VOORTGANG_START)
  })
})
