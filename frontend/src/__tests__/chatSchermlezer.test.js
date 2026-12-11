// @vitest-environment jsdom
// #589 (mobiel B5, B7): de stopknop heeft een naam voor een schermlezer, en het klaar antwoord wordt als
// platte tekst aangekondigd; op het scherm blijft het opgemaakt.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import axe from 'axe-core'
import { MAX_MESSAGE_CHARS } from '../constants'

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
import ChatInputFooter from '../components/ChatInputFooter'
import { zetFocusNaWissel } from '../focusNa'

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

beforeEach(() => {
  localStorage.clear()
  chat.messages = []
  chat.busy = false
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
})

// Toegankelijke naam zoals getByRole hem ziet: aria-label gaat voor de tekst.
const knopMetNaam = naam => [...container.querySelectorAll('button')]
  .find(b => (b.getAttribute('aria-label') ?? b.textContent.trim()) === naam)

describe('stopknop (#589, B5)', () => {
  const footer = busy => createElement(ChatInputFooter, {
    connected: true, busy, models: [], selectedModel: '', onModelChange: vi.fn(), onStop: vi.fn(),
    onSend: vi.fn(), canSend: true, max: MAX_MESSAGE_CHARS,
  })

  it('heeft tijdens genereren de naam "Stop genereren" en houdt zijn tooltip', async () => {
    await render(footer(true))
    const stop = knopMetNaam('Stop genereren')
    expect(stop).toBeDefined()
    expect(stop.getAttribute('title')).toBe('Stop genereren')
    expect(knopMetNaam('Verstuur bericht')).toBeUndefined()
  })

  // #1087: de server heeft even nodig voor een tool die hij niet kan afbreken; de knop zegt dat de stop is aangekomen.
  it('heet "Stoppen…" zodra erop is gedrukt, tot de server de run beëindigt', async () => {
    await render(createElement(ChatInputFooter, {
      connected: true, busy: true, stopping: true, models: [], selectedModel: '', onModelChange: vi.fn(),
      onStop: vi.fn(), onSend: vi.fn(), canSend: true, max: MAX_MESSAGE_CHARS,
    }))
    const knop = knopMetNaam('Stoppen…')
    expect(knop).toBeDefined()
    expect(knop.getAttribute('title')).toBe('Stoppen…')
    expect(knop.getAttribute('aria-disabled')).toBe('true')
    expect(knopMetNaam('Stop genereren')).toBeUndefined()
  })

  it('is er niet als er niets loopt', async () => {
    await render(footer(false))
    expect(knopMetNaam('Stop genereren')).toBeUndefined()
    expect(knopMetNaam('Verstuur bericht')).toBeDefined()
  })
})

describe('aankondiging van het antwoord (#589, B7)', () => {
  const ANTWOORD = [
    '**Onderzoeksvraag:** hoeveel mbo-studenten zijn er?',
    '',
    '| Jaar | Aantal |',
    '| --- | --- |',
    '| 2023 | 518.940 |',
  ].join('\n')
  const vraag = { id: 1, role: 'user', content: 'Hoeveel mbo-studenten?', done: true }
  const antwoord = (extra = {}) => ({ id: 2, role: 'assistant', content: ANTWOORD, tools: [], done: true, ...extra })
  const aankondiging = () => container.querySelector('.sr-only[aria-live="polite"]').textContent

  it('leest een klaar antwoord voor zonder * en |, met alle woorden', async () => {
    chat.messages = [vraag, antwoord()]
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))

    const tekst = aankondiging()
    expect(tekst).not.toMatch(/[*|]/)
    for (const woord of ['Onderzoeksvraag', 'mbo-studenten', 'Jaar', 'Aantal', '2023', '518.940']) {
      expect(tekst).toContain(woord)
    }
  })

  it('laat het antwoord op het scherm opgemaakt', async () => {
    chat.messages = [vraag, antwoord()]
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))

    const bubbel = container.querySelector('.message.assistant .message-bubble')
    expect(bubbel.querySelector('strong').textContent).toBe('Onderzoeksvraag:')
    expect(bubbel.querySelector('table')).not.toBeNull()
  })

  it('blijft leeg terwijl er iets loopt', async () => {
    chat.messages = [vraag, antwoord()]
    chat.busy = true
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(aankondiging()).toBe('')
  })

  it('blijft leeg bij een antwoord dat nog niet klaar is', async () => {
    chat.messages = [vraag, antwoord({ done: false })]
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(aankondiging()).toBe('')
  })

  // #1254: een getal dat de controle nog toetst, wordt pas na message_end aangekondigd; op het scherm wacht het.
  it('kondigt een gecontroleerd getal pas aan als het antwoord klaar is', async () => {
    const regel = (await import('./fixtures/getalregel.json')).default
    chat.messages = [vraag, antwoord({ done: false, content: 'Er zijn 27.135 studenten.', getalregel: regel })]
    chat.busy = true
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(aankondiging()).toBe('')
    expect(container.querySelector('.message.assistant').textContent).not.toContain('27.135')
    expect(container.querySelector('[aria-label="getal wordt gecontroleerd"]')).not.toBeNull()

    act(() => root.unmount())
    container.remove()
    chat.messages = [vraag, antwoord({ content: 'Er zijn 27.135 studenten.' })]
    chat.busy = false
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(aankondiging()).toContain('27.135')
  })

  it('blijft leeg als het laatste bericht een vraag is', async () => {
    chat.messages = [vraag, antwoord(), { id: 3, role: 'user', content: 'Nog een vraag', done: true }]
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(aankondiging()).toBe('')
  })
})

// #1386: "Genereren gestopt" stond alleen op het scherm; de aankondiging las het halve antwoord voor alsof het klaar was.
describe('aankondiging van een gestopt, afgebroken of leeg antwoord (#1386)', () => {
  const vraag = { id: 1, role: 'user', content: 'Hoeveel mbo-studenten?', done: true }
  const aankondiging = () => container.querySelector('.sr-only[aria-live="polite"]').textContent

  it('zegt na een stop tijdens het streamen "Genereren gestopt", na de gedeeltelijke tekst', async () => {
    chat.messages = [vraag, { id: 2, role: 'assistant', content: 'Er zijn veel', tools: [], done: false }]
    chat.busy = true
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    // De live-regio staat er al voordat de tekst komt: alleen zo leest een schermlezer de wijziging voor.
    const regio = container.querySelector('.sr-only[aria-live="polite"]')
    expect(regio.textContent).toBe('')

    chat.messages = [vraag, { id: 2, role: 'assistant', content: 'Er zijn veel', tools: [], done: true, stopped: true }]
    chat.busy = false
    await act(async () => { root.render(createElement(ChatPage, { settings: {}, user: 'gast' })) })
    expect(container.querySelector('.sr-only[aria-live="polite"]')).toBe(regio)
    expect(aankondiging()).toBe('Er zijn veel Genereren gestopt')
  })

  it('zegt "Genereren gestopt" ook bij een stop zonder tekst (tijdens de stappen)', async () => {
    chat.messages = [vraag, { id: 2, role: 'assistant', content: '', tools: [], done: true, stopped: true }]
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(aankondiging()).toBe('Genereren gestopt')
  })

  it('kondigt een afgebroken en een leeg antwoord aan', async () => {
    chat.messages = [vraag, { id: 2, role: 'assistant', content: 'Deel', tools: [], done: true, truncated: true }]
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(aankondiging()).toBe('Deel Antwoord afgebroken: de maximale lengte is bereikt.')

    act(() => root.unmount())
    container.remove()
    chat.messages = [vraag, { id: 2, role: 'assistant', content: '', tools: [], done: true, empty: true }]
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(aankondiging()).toBe('Geen antwoord ontvangen — stuur je vraag opnieuw')
  })

  // #1618: een gestopt antwoord kreeg de controle nooit; de aankondiging leest zijn getallen niet voor.
  it('leest na een stop geen ongecontroleerd getal voor, en zegt waarom het er niet staat', async () => {
    const regel = (await import('./fixtures/getalregel.json')).default
    chat.messages = [vraag, { id: 2, role: 'assistant', content: 'Er zijn 27.135 studenten.', tools: [], done: true, stopped: true, getalregel: regel }]
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(aankondiging()).not.toContain('27.135')
    expect(aankondiging()).toBe('Er zijn … studenten. Genereren gestopt Getallen niet getoond: dit antwoord is niet gecontroleerd.')
  })

  it('laat een stop door de tijdsgrens of door weggaan aan hun eigen statusregel', async () => {
    chat.messages = [vraag, { id: 2, role: 'assistant', content: 'Deel', tools: [], done: true, stopped: true, timeout: true }]
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(aankondiging()).toBe('Deel')
  })
})


// #1528: een schermlezer hoorde niet wie er sprak; de avatar las "?" of niets voor. Elke beurt heeft nu een kop
// "Jouw vraag" of "Antwoord", en de avatar is versiering.
describe('wie spreekt (#1528)', () => {
  const tabel = jaar => ['| Jaar | Aantal |', '| --- | --- |', `| ${jaar} | 518.940 |`].join('\n')
  const twee = [
    { id: 1, role: 'user', content: 'Hoeveel mbo-studenten?', done: true },
    { id: 2, role: 'assistant', content: `Zo veel.\n\n${tabel(2023)}`, tools: [], done: true },
    { id: 3, role: 'user', content: 'En in 2024?', done: true },
    { id: 4, role: 'assistant', content: `Iets meer.\n\n${tabel(2024)}`, tools: [], done: true },
  ]
  const koppen = () => [...container.querySelectorAll('.chat-messages h2')].map(h => h.textContent)

  it('een vraag heeft de kop "Jouw vraag", een antwoord "Antwoord"', async () => {
    chat.messages = twee.slice(0, 2)
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(container.querySelector('.message.user h2').textContent).toBe('Jouw vraag')
    expect(container.querySelector('.message.assistant h2').textContent).toBe('Antwoord')
  })

  it('de avatars zijn verborgen voor een schermlezer, ook de "?" zonder profiel', async () => {
    chat.messages = twee.slice(0, 2)
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    const avatars = [...container.querySelectorAll('.message-avatar')]
    expect(avatars.length).toBeGreaterThanOrEqual(2)
    for (const avatar of avatars) expect(avatar.getAttribute('aria-hidden')).toBe('true')
  })

  it('met twee beurten geven de koppen vraag, antwoord, vraag, antwoord', async () => {
    chat.messages = twee
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(koppen()).toEqual(['Jouw vraag', 'Antwoord', 'Jouw vraag', 'Antwoord'])
  })

  // #1534: twee antwoorden met elk een tabel met dezelfde eerste kolomkop gaven twee regio's "Tabel: Jaar".
  it('een tabel noemt de vraag van zijn antwoord, zodat elke naam uniek is', async () => {
    chat.messages = twee
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    const namen = [...container.querySelectorAll('.tabel-scroll[role="region"]')].map(r => r.getAttribute('aria-label'))
    expect(namen).toEqual(['Tabel: Jaar, bij vraag 1', 'Tabel: Jaar, bij vraag 2'])
    const { violations } = await axe.run(container.querySelector('.chat-messages'), { runOnly: ['landmark-unique'] })
    expect(violations).toEqual([])
  })
})

// #1532: "Probeer de chat →" op de homepagina verdwijnt met de pagina; de focus viel op <body>. Eén regel: wie naar de
// chat navigeert vanaf een knop die verdwijnt, zet een doel (zetFocusNaWissel); de chat zet de focus daar bij het laden.
// Zonder doel (het menu, een herlaadbeurt) blijft de focus waar hij is.
describe('focus bij het openen van de chat (#1532)', () => {
  it('met een doel staat de focus in het invoerveld "Chatbericht"', async () => {
    zetFocusNaWissel('.chat-input', '.chat-main h1')
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(document.activeElement.getAttribute('aria-label')).toBe('Chatbericht')
  })

  it('zonder doel (via het menu) blijft de focus waar hij was', async () => {
    const menulink = document.createElement('a')
    menulink.href = '/chat'
    document.body.appendChild(menulink)
    menulink.focus()
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(document.activeElement).toBe(menulink)
    menulink.remove()
  })

  it('een doel geldt één keer', async () => {
    zetFocusNaWissel('.chat-input')
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    act(() => root.unmount())
    container.remove()
    document.activeElement?.blur()
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(document.activeElement).toBe(document.body)
  })
})
