// @vitest-environment jsdom
// #1623: een vraag die je typt maar nog niet verstuurde, blijft per gesprek in de browser staan, over herladen en
// een andere pagina heen. Versturen, een ander of nieuw gesprek, verwijderen en de sessie wissen hem op de juiste
// plek; kapotte opslag laat de chat gewoon werken.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { FakeWebSocket } from './fakeWebSocket'
import { STORAGE_CONCEPTEN, STORAGE_CURRENT_CHAT } from '../constants'
import { bewaarConcept, heeftConcept, leesConcept, MAX_CONCEPTEN, verplaatsConcept, wisConcept } from '../conceptOpslag'
import { clearLocalSessionData } from '../sessionData'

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
const CONCEPT = 'Hoeveel mbo-studenten zijn er in Utrecht'

let root = null
let container = null
let ws

beforeEach(() => {
  localStorage.clear()
  FakeWebSocket.reset()
  globalThis.WebSocket = FakeWebSocket
})

afterEach(() => {
  vi.restoreAllMocks()
  if (root) act(() => root.unmount())
  container?.remove()
  root = null
  container = null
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

const veld = () => container.querySelector('textarea.chat-input')
const vragen = () => ws.sent.filter(m => m.action === 'message').map(m => m.content)
const concepten = () => JSON.parse(localStorage.getItem(STORAGE_CONCEPTEN) || '{}')
const gesprekId = () => JSON.parse(localStorage.getItem(STORAGE_CURRENT_CHAT) || 'null')?.id

async function mount(props = {}) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(ChatPage, { settings: {}, user: 'gast', ...props })) })
  ws = FakeWebSocket.last
  await act(async () => { ws.open() })
}

// Weg van de chat (naar Rapporten) of herladen: de pagina gaat weg; bij herladen eerst pagehide.
async function weg({ herladen = false } = {}) {
  if (herladen) await act(async () => { window.dispatchEvent(new Event('pagehide')) })
  act(() => root.unmount())
  container.remove()
  root = null
  FakeWebSocket.reset()
}

async function vraagMetAntwoord(vraag = VRAAG) {
  await typ(veld(), vraag)
  await enter(veld())
  await act(async () => {
    ws.emit({ type: 'message_start' })
    ws.emit({ type: 'message_end', content: 'Het hbo had veel eerstejaars.', bronnen: [] })
  })
}

describe('conceptOpslag', () => {
  it('bewaart per gesprek, en een leeg concept haalt zijn ingang weg', () => {
    bewaarConcept('a', 'eerste')
    bewaarConcept('b', 'tweede')
    expect(leesConcept('a')).toBe('eerste')
    expect(leesConcept('b')).toBe('tweede')
    expect(heeftConcept('c')).toBe(false)

    bewaarConcept('a', '')
    expect(concepten()).toEqual({ b: 'tweede' })
    bewaarConcept('b', '   ')
    expect(localStorage.getItem(STORAGE_CONCEPTEN)).toBeNull()
  })

  it('wist en verplaatst een concept', () => {
    bewaarConcept('a', 'tekst')
    verplaatsConcept('a', 'b')
    expect(concepten()).toEqual({ b: 'tekst' })
    wisConcept('b')
    expect(leesConcept('b')).toBe('')
  })

  it('houdt hooguit MAX_CONCEPTEN ingangen, het oudste gaat eruit', () => {
    for (let i = 0; i <= MAX_CONCEPTEN; i++) bewaarConcept(`g${i}`, `concept ${i}`)
    expect(Object.keys(concepten()).length).toBe(MAX_CONCEPTEN)
    expect(leesConcept('g0')).toBe('')
    expect(leesConcept(`g${MAX_CONCEPTEN}`)).toBe(`concept ${MAX_CONCEPTEN}`)
  })

  it('overleeft kapotte en geblokkeerde opslag', () => {
    localStorage.setItem(STORAGE_CONCEPTEN, '{kapot')
    expect(leesConcept('a')).toBe('')
    localStorage.setItem(STORAGE_CONCEPTEN, '["geen map"]')
    expect(leesConcept('a')).toBe('')
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new DOMException('vol', 'QuotaExceededError') })
    expect(() => bewaarConcept('a', 'tekst')).not.toThrow()
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new DOMException('geblokkeerd', 'SecurityError') })
    expect(leesConcept('a')).toBe('')
  })

  it('gaat mee met het wissen van de sessiegegevens', () => {
    bewaarConcept('a', 'tekst')
    clearLocalSessionData()
    expect(localStorage.getItem(STORAGE_CONCEPTEN)).toBeNull()
  })
})

describe('het concept op de chatpagina (#1623)', () => {
  it('staat na herladen weer in het veld van hetzelfde gesprek', async () => {
    await mount()
    await vraagMetAntwoord()
    await typ(veld(), CONCEPT)
    const id = gesprekId()
    expect(concepten()).toEqual({ [id]: CONCEPT })

    await weg({ herladen: true })
    await mount()

    expect(gesprekId()).toBe(id)
    expect(veld().value).toBe(CONCEPT)
  })

  it('staat na herladen ook terug in een gesprek zonder vragen', async () => {
    await mount()
    await typ(veld(), CONCEPT)

    await weg({ herladen: true })
    await mount()

    expect(veld().value).toBe(CONCEPT)
  })

  it('staat na Rapporten en terug weer in het veld, in hetzelfde gesprek', async () => {
    await mount()
    await vraagMetAntwoord()
    await typ(veld(), CONCEPT)

    await weg()
    await mount()

    expect(veld().value).toBe(CONCEPT)
    expect(container.querySelector('.message.user .message-bubble').textContent).toContain(VRAAG)
  })

  it('zonder concept begint de chat na een andere pagina leeg, zoals voorheen', async () => {
    await mount()
    await vraagMetAntwoord()

    await weg()
    await mount()

    expect(veld().value).toBe('')
    expect(container.querySelector('.message.user')).toBeNull()
  })

  it('verdwijnt na versturen', async () => {
    await mount()
    await typ(veld(), CONCEPT)
    expect(Object.values(concepten())).toEqual([CONCEPT])

    await enter(veld())

    expect(vragen()).toEqual([CONCEPT])
    expect(localStorage.getItem(STORAGE_CONCEPTEN)).toBeNull()
  })

  it('blijft staan als versturen niet lukt', async () => {
    await mount()
    await vraagMetAntwoord()
    await typ(veld(), 'Tweede vraag')
    await enter(veld())
    await act(async () => { ws.emit({ type: 'message_start' }) })
    // Tijdens het antwoord: de composer weigert, het concept blijft in het veld en in de opslag.
    await typ(veld(), CONCEPT)
    await enter(veld())

    expect(vragen()).toEqual([VRAAG, 'Tweede vraag'])
    expect(veld().value).toBe(CONCEPT)
    expect(Object.values(concepten())).toEqual([CONCEPT])
  })

  it('"Nieuw gesprek" toont een leeg veld; het oude gesprek houdt zijn concept', async () => {
    await mount()
    await vraagMetAntwoord()
    await typ(veld(), CONCEPT)
    const oud = gesprekId()

    await act(async () => container.querySelector('.new-chat-btn').click())

    expect(veld().value).toBe('')
    expect(concepten()).toEqual({ [oud]: CONCEPT })
  })

  it('een concept in een gesprek zonder vragen gaat weg met "Nieuw gesprek": dat gesprek komt nergens terug', async () => {
    await mount()
    await vraagMetAntwoord()
    await act(async () => container.querySelector('.new-chat-btn').click())
    await typ(veld(), CONCEPT)

    await act(async () => container.querySelector('.new-chat-btn').click())

    expect(veld().value).toBe('')
    expect(localStorage.getItem(STORAGE_CONCEPTEN)).toBeNull()
  })

  it('een teruggezet concept krijgt de tekenlimiet en blijft "over" staan', async () => {
    const max = 20
    await mount({ maxMessageChars: max })
    const lang = 'x'.repeat(max + 5)
    await typ(veld(), lang)
    await weg({ herladen: true })

    await mount({ maxMessageChars: max })

    expect(veld().value).toBe(lang)
    const teller = container.querySelector('.message-counter')
    expect(teller.classList.contains('message-counter--over')).toBe(true)
    expect(teller.textContent).toContain('te lang')
    await enter(veld())
    expect(vragen()).toEqual([])
    expect(veld().value).toBe(lang)
  })

  it('een teruggezet concept krijgt de waarschuwing voor persoonsgegevens', async () => {
    await mount()
    await typ(veld(), 'Mail jan.jansen@example.nl de cijfers')
    await weg({ herladen: true })

    await mount()

    const melding = container.querySelector('.context-limit-banner--warn[role="status"]')
    expect(melding).not.toBeNull()
    expect(melding.textContent).toContain('een e-mailadres')
  })

  it('kapotte opslag laat de chat werken met een leeg veld', async () => {
    localStorage.setItem(STORAGE_CONCEPTEN, '{kapot')

    await mount()

    expect(veld().value).toBe('')
    await typ(veld(), VRAAG)
    await enter(veld())
    expect(vragen()).toEqual([VRAAG])
  })

  it('geblokkeerde opslag laat de chat werken', async () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new DOMException('vol', 'QuotaExceededError') })

    await mount()
    await typ(veld(), VRAAG)

    expect(veld().value).toBe(VRAAG)
    await enter(veld())
    expect(vragen()).toEqual([VRAAG])
  })

  it('een vervolgvraag overschrijft het concept zonder te vragen, en wordt ook bewaard', async () => {
    await mount()
    await typ(veld(), VRAAG)
    await enter(veld())
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'message_end', content: 'Het hbo had veel eerstejaars.', bronnen: [], vervolgvragen: ['Welke instelling groeit het meest?'] })
    })
    await typ(veld(), CONCEPT)

    const groep = container.querySelector('[role="group"][aria-labelledby]')
    await act(async () => groep.querySelector('button.suggested-btn').click())

    expect(document.querySelector('[role="alertdialog"]')).toBeNull()
    expect(veld().value).toBe('Welke instelling groeit het meest?')
    expect(Object.values(concepten())).toEqual(['Welke instelling groeit het meest?'])
  })
})
