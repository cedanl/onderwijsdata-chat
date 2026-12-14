// @vitest-environment jsdom
// #1692: een gesprek dat op een ander apparaat verderging, opende bij binnenkomst op /chat uit de lokale kopie, zonder
// de server te vragen. Verder werken gaf dan een 409 en een "(afsplitsing)". Nu haalt de pagina de serverversie op en
// toont die als zij nieuwer is; wat de gebruiker intussen doet, gaat voor.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'

const api = vi.hoisted(() => ({
  fetchWorkbooks: vi.fn().mockResolvedValue([]),
  putWorkbook: vi.fn().mockResolvedValue({}),
  deleteWorkbookApi: vi.fn().mockResolvedValue({}),
  fetchConversations: vi.fn().mockResolvedValue([]),
  fetchConversation: vi.fn(),
  putConversation: vi.fn().mockResolvedValue({}),
  renameConversationApi: vi.fn().mockResolvedValue({}),
  deleteConversationApi: vi.fn().mockResolvedValue({}),
  fetchSettingsConfig: vi.fn().mockResolvedValue({}),
}))
vi.mock('../api', async importOriginal => ({ ...await importOriginal(), ...api }))
vi.mock('react-plotly.js', () => ({ default: () => null }))
vi.mock('react-markdown', () => ({ default: ({ children }) => children }))

const chatState = vi.hoisted(() => ({ messages: [], busy: false, toasts: [], openConversation: null }))
vi.mock('../hooks/useChat', () => ({
  useChat: () => ({
    messages: chatState.messages, busy: chatState.busy, withBufferedText: all => all,
    rejectedDraft: null, clearRejectedDraft: () => {}, thinking: false, connected: true, resetting: false,
    historyDataKeys: 0, toasts: chatState.toasts, reportBusy: false, reportProgress: null, reportSpec: null,
    send: vi.fn(() => true), sendClarification: vi.fn(), sendSettings: vi.fn(), sendHistory: vi.fn(), stop: vi.fn(),
    generateReport: vi.fn(), cancelReport: vi.fn(), clearReport: vi.fn(), clear: vi.fn(), startNewConversation: vi.fn(),
    openConversation: chatState.openConversation, addToast: () => () => {},
  }),
}))

import ChatPage from '../pages/ChatPage'
import { STORAGE_CONVERSATIONS, STORAGE_CURRENT_CHAT, STORAGE_TOKEN } from '../constants'
import { noteerOpgeslagen, isOpgeslagen } from '../gesprekOpslag'
import { bewaarConcept, leesConcept } from '../conceptOpslag'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }
window.matchMedia ??= q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

const ID = 'c-ander-apparaat'
const v1 = { id: 1, role: 'user', content: 'Hoeveel studenten heeft het hbo?', done: true }
const a1 = { id: 2, role: 'assistant', content: 'In 2024 waren er 470.000.', done: true }
const v2 = { id: 3, role: 'user', content: 'En hoeveel daarvan in Utrecht?', done: true }
const a2 = { id: 4, role: 'assistant', content: 'In Utrecht 61.000.', done: true }
const v3 = { id: 5, role: 'user', content: 'En in Amsterdam?', done: true }
const a3 = { id: 6, role: 'assistant', content: 'In Amsterdam 72.000.', done: true }
const LOKAAL = [v1, a1]
const OP_SERVER = [v1, a1, v2, a2]

let root
let container

// De lokale kopie zoals een vorige bezoek haar achterliet: bewaard op de server, met de tijd van die opslag in de lijst.
function lokaleKopie(messages = LOKAAL, timestamp = 1_700_000_000_000) {
  localStorage.setItem(STORAGE_CURRENT_CHAT, JSON.stringify({ id: ID, messages }))
  localStorage.setItem(STORAGE_CONVERSATIONS, JSON.stringify([{ id: ID, title: 'Hoeveel studenten heeft het hbo?', timestamp }]))
  noteerOpgeslagen(ID, JSON.stringify(messages))
}

function uitgesteld() {
  let resolve, reject
  const promise = new Promise((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}

beforeEach(() => {
  localStorage.clear()
  localStorage.setItem(STORAGE_TOKEN, 'tok')
  chatState.messages = []
  chatState.busy = false
  chatState.toasts = []
  chatState.openConversation = vi.fn()
  api.fetchConversation.mockReset()
  api.putConversation.mockReset().mockResolvedValue({})
})

afterEach(async () => {
  if (root) await act(async () => root.unmount())
  container?.remove()
  root = null
  vi.restoreAllMocks()
})

async function render() {
  await act(async () => { root.render(createElement(ChatPage, { user: 'u' })) })
}

async function mountChat() {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await render()
}

const tekst = () => container.querySelector('.chat-messages').textContent
const status = () => container.querySelector('.chat-messages .restored-banner[role="status"]')

describe('bij binnenkomst de serverversie (#1692)', () => {
  it('haalt het gesprek op en toont de serverversie als die meer vragen heeft', async () => {
    lokaleKopie()
    api.fetchConversation.mockResolvedValue({ id: ID, title: 't', timestamp: 1_700_000_500, messages: OP_SERVER })
    await mountChat()

    expect(api.fetchConversation).toHaveBeenCalledWith(ID)
    expect(tekst()).toContain(v2.content)
    expect(tekst()).toContain(a2.content)
    expect(chatState.openConversation).toHaveBeenCalledWith(OP_SERVER, ID)
    expect(status().textContent).toBe('Bijgewerkt met de nieuwste versie van de server.')
    // De lokale kopie volgt, zodat ook een volgend herladen de nieuwe versie toont.
    expect(JSON.parse(localStorage.getItem(STORAGE_CURRENT_CHAT)).messages.map(m => m.content))
      .toEqual(OP_SERVER.map(m => m.content))
    // Wat net van de server kwam, gaat niet terug.
    expect(api.putConversation).not.toHaveBeenCalled()
  })

  it('toont de serverversie bij evenveel vragen en een latere tijd', async () => {
    lokaleKopie(LOKAAL, 1_700_000_000_000)
    const beter = { ...a1, content: 'In 2024 waren er 471.500 (bijgewerkt).' }
    api.fetchConversation.mockResolvedValue({ id: ID, title: 't', timestamp: 1_700_000_900, messages: [v1, beter] })
    await mountChat()
    expect(tekst()).toContain(beter.content)
    expect(tekst()).not.toContain(a1.content)
  })

  it('laat de lokale kopie staan als de server niet nieuwer is, zonder melding', async () => {
    lokaleKopie(LOKAAL, 1_700_000_000_000)
    const ander = { ...a1, content: 'Een oudere tekst.' }
    api.fetchConversation.mockResolvedValue({ id: ID, title: 't', timestamp: 1_699_000_000, messages: [v1, ander] })
    await mountChat()
    expect(tekst()).toContain(a1.content)
    expect(tekst()).not.toContain(ander.content)
    expect(status()).toBeNull()
    expect(chatState.openConversation).not.toHaveBeenCalled()
  })

  it('laat de lokale kopie staan als de server het gesprek niet kent (404), zonder melding', async () => {
    lokaleKopie()
    api.fetchConversation.mockRejectedValue(Object.assign(new Error('Gesprek niet gevonden'), { status: 404 }))
    await mountChat()
    expect(tekst()).toContain(a1.content)
    expect(status()).toBeNull()
  })

  it.each([
    ['het netwerk', new TypeError('Failed to fetch')],
    ['een 5xx', Object.assign(new Error('API 503'), { status: 503 })],
  ])('zegt "Mogelijk niet de nieuwste versie" als het ophalen mislukt door %s', async (_naam, fout) => {
    lokaleKopie()
    api.fetchConversation.mockRejectedValue(fout)
    await mountChat()
    expect(tekst()).toContain(a1.content)
    expect(status()).not.toBeNull()
    expect(status().textContent).toContain('Mogelijk niet de nieuwste versie')
    expect(chatState.openConversation).not.toHaveBeenCalled()
  })

  it('vraagt niets bij een leeg gesprek', async () => {
    await mountChat()
    expect(api.fetchConversation).not.toHaveBeenCalled()
  })
})

describe('wat de gebruiker intussen doet, gaat voor (#1692)', () => {
  it('negeert de serverversie als er intussen een beurt loopt', async () => {
    lokaleKopie()
    const antwoord = uitgesteld()
    api.fetchConversation.mockReturnValue(antwoord.promise)
    await mountChat()
    chatState.busy = true
    chatState.messages = [v3, { id: 7, role: 'assistant', content: '', done: false }]
    await render()
    await act(async () => antwoord.resolve({ id: ID, timestamp: 1_700_000_500, messages: OP_SERVER }))
    expect(tekst()).not.toContain(v2.content)
    expect(tekst()).toContain(v3.content)
    expect(chatState.openConversation).not.toHaveBeenCalled()
  })

  it('negeert de serverversie als de gebruiker intussen typte', async () => {
    lokaleKopie()
    const antwoord = uitgesteld()
    api.fetchConversation.mockReturnValue(antwoord.promise)
    await mountChat()
    const veld = container.querySelector('textarea.chat-input')
    const zet = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set
    await act(async () => {
      zet.call(veld, 'En in Amsterdam')
      veld.dispatchEvent(new Event('input', { bubbles: true }))
    })
    await act(async () => antwoord.resolve({ id: ID, timestamp: 1_700_000_500, messages: OP_SERVER }))
    expect(tekst()).not.toContain(v2.content)
    expect(veld.value).toBe('En in Amsterdam')
    expect(chatState.openConversation).not.toHaveBeenCalled()
  })

  it('houdt het niet-verstuurde concept als de serverversie wordt getoond', async () => {
    lokaleKopie()
    bewaarConcept(ID, 'Hoeveel in Rotterdam')
    api.fetchConversation.mockResolvedValue({ id: ID, timestamp: 1_700_000_500, messages: OP_SERVER })
    await mountChat()
    expect(tekst()).toContain(v2.content)
    expect(container.querySelector('textarea.chat-input').value).toBe('Hoeveel in Rotterdam')
    expect(leesConcept(ID)).toBe('Hoeveel in Rotterdam')
  })

  it('schrijft niets terug als de sessie tijdens het ophalen eindigt (#507)', async () => {
    lokaleKopie()
    const antwoord = uitgesteld()
    api.fetchConversation.mockReturnValue(antwoord.promise)
    await mountChat()
    // Uitloggen wist het token en de gegevens van de sessie vóór het antwoord binnenkomt.
    localStorage.clear()
    await act(async () => antwoord.resolve({ id: ID, timestamp: 1_700_000_500, messages: OP_SERVER }))
    expect(tekst()).not.toContain(v2.content)
    expect(localStorage.getItem(STORAGE_CURRENT_CHAT)).toBeNull()
    expect(chatState.openConversation).not.toHaveBeenCalled()
  })

  it('meldt niets na een sessie-einde tijdens een mislukt ophalen', async () => {
    lokaleKopie()
    const antwoord = uitgesteld()
    api.fetchConversation.mockReturnValue(antwoord.promise)
    await mountChat()
    localStorage.clear()
    await act(async () => antwoord.reject(new TypeError('Failed to fetch')))
    expect(status()).toBeNull()
  })
})

describe('verder werken na de serverversie (#1692)', () => {
  it('bewaart een nieuwe vraag als vervolg van de serverversie, zonder afsplitsing', async () => {
    lokaleKopie()
    api.fetchConversation.mockResolvedValue({ id: ID, title: 't', timestamp: 1_700_000_500, messages: OP_SERVER })
    await mountChat()
    expect(isOpgeslagen(ID, JSON.stringify(OP_SERVER))).toBe(true)

    chatState.messages = [v3, a3]
    await render()

    const puts = api.putConversation.mock.calls
    expect(puts).toHaveLength(1)
    expect(puts[0][0]).toBe(ID)
    expect(puts[0][1].messages.map(m => m.content)).toEqual([...OP_SERVER, v3, a3].map(m => m.content))
    expect(puts[0][1].title).not.toContain('(afsplitsing)')
    const lijst = JSON.parse(localStorage.getItem(STORAGE_CONVERSATIONS))
    expect(lijst.map(c => c.id)).toEqual([ID])
    expect(lijst.some(c => c.title.includes('(afsplitsing)'))).toBe(false)
  })
})
