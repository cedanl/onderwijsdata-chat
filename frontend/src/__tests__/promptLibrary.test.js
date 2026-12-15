// @vitest-environment jsdom
// #1324: in de lege chat staat onder de startvragen een verwijzing naar de sjablonen in de Prompt Library.
// #1325: de voettekst van de startpagina heeft een blok "Meer van Npuls" met een link naar de library.
// Beide alleen met een adres (PROMPT_LIBRARY_BASE_URL via /api/config); leeg betekent niets tonen.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { PROMPT_LIBRARY_TAG, promptLibrarySjablonen, promptLibraryStart } from '../promptLibrary'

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
  fetchCatalogCounts: () => new Promise(() => {}),
  fetchVersion: vi.fn().mockResolvedValue({ version: '2.8.0' }),
}))
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

const chat = vi.hoisted(() => ({ messages: [] }))
vi.mock('../hooks/useChat', () => ({
  useChat: () => ({
    messages: chat.messages, busy: false, rejectedDraft: null, clearRejectedDraft: () => {}, thinking: false,
    connected: true, resetting: false, historyDataKeys: 0, toasts: [], reportBusy: false, reportProgress: null,
    reportSpec: null, send: vi.fn(() => true), sendClarification: vi.fn(), sendSettings: vi.fn(), sendHistory: vi.fn(),
    stop: vi.fn(), generateReport: vi.fn(), cancelReport: vi.fn(), clearReport: vi.fn(), clear: vi.fn(),
    startNewConversation: vi.fn(), addToast: vi.fn(),
  }),
}))

import ChatPage from '../pages/ChatPage'
import HomePage from '../pages/HomePage'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }

const BASIS = 'https://prompts.example.nl'
const SJABLONEN = 'https://prompts.example.nl/?tag=tag%3AEDUdata'
const ZIN = 'Weet je niet welke vraag je moet stellen? Bekijk de sjablonen in de Prompt Library.'

let root
let container

function scherm(smal) {
  window.matchMedia = q => ({ matches: smal && q === '(max-width: 1024px)', media: q, addEventListener() {}, removeEventListener() {} })
}

async function toon(element) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(MemoryRouter, null, element)) })
}

const chatPagina = props => createElement(ChatPage, { settings: {}, user: 'gast', ...props })
// De regel naar de veelgestelde vragen (#1697) deelt de opmaak, maar is geen Prompt Library-tip.
const tips = () => [...container.querySelectorAll('.prompt-library-tip:not(.hulp-tip)')]
const tipLinks = () => [...container.querySelectorAll('a')].filter(a => a.getAttribute('href') === SJABLONEN)
const blok = () => container.querySelector('.home-meer-npuls')

beforeEach(() => {
  localStorage.clear()
  chat.messages = []
  scherm(false)
})

afterEach(() => {
  if (root) act(() => root.unmount())
  container?.remove()
  root = null
  container = null
  delete window.matchMedia
})

describe('de adressen van de Prompt Library', () => {
  it('bouwt de startpagina en het filter op tag:EDUdata zoals de library zelf', () => {
    expect(promptLibraryStart(BASIS)).toBe('https://prompts.example.nl/')
    expect(promptLibrarySjablonen(BASIS)).toBe(SJABLONEN)
    expect(promptLibrarySjablonen(BASIS)).toBe(`${BASIS}/?tag=${encodeURIComponent(PROMPT_LIBRARY_TAG)}`)
  })

  it('laat een slot-/ weg en houdt een poort', () => {
    expect(promptLibraryStart(`${BASIS}/`)).toBe('https://prompts.example.nl/')
    expect(promptLibrarySjablonen('https://prompts.example.nl:8443')).toBe('https://prompts.example.nl:8443/?tag=tag%3AEDUdata')
  })

  it.each(['', '   ', null, undefined, 42, 'http://prompts.example.nl', 'javascript:alert(1)', 'https://prompts.example.nl/pad',
    'https://prompts.example.nl?x=1', 'https://a@prompts.example.nl', '//prompts.example.nl'])(
    'geeft geen link zonder geldig https-adres (%s)', waarde => {
      expect(promptLibraryStart(waarde)).toBeNull()
      expect(promptLibrarySjablonen(waarde)).toBeNull()
    })
})

describe('verwijzing in de lege chat (#1324)', () => {
  it('staat er niet zonder adres', async () => {
    await toon(chatPagina({ promptLibraryBaseUrl: '' }))
    expect(container.querySelector('.chat-welcome')).not.toBeNull()
    expect(tips()).toHaveLength(0)
    expect(container.textContent).not.toContain('Prompt Library')
  })

  it('staat er ook niet zonder prop', async () => {
    await toon(chatPagina())
    expect(tips()).toHaveLength(0)
  })

  for (const [naam, smal] of [['desktop (zijbalk)', false], ['telefoon (welkomstblok)', true]]) {
    it(`staat met adres precies één keer onder de startvragen op ${naam}`, async () => {
      scherm(smal)
      await toon(chatPagina({ promptLibraryBaseUrl: BASIS }))
      expect(tips()).toHaveLength(1)
      expect(tips()[0].textContent).toBe(ZIN)
      expect(tipLinks()).toHaveLength(1)
      const plek = smal ? '.chat-welcome-suggestions' : '.chat-sidebar'
      expect(container.querySelector(plek).contains(tips()[0])).toBe(true)
    })
  }

  it('linkt naar de sjablonen op een andere site, in een nieuw tabblad, en zegt dat', async () => {
    await toon(chatPagina({ promptLibraryBaseUrl: BASIS }))
    const [link] = tipLinks()
    expect(link.getAttribute('href')).toBe(SJABLONEN)
    expect(link.getAttribute('target')).toBe('_blank')
    expect(link.getAttribute('rel')).toBe('noopener noreferrer')
    expect(link.getAttribute('aria-label')).toBe('Bekijk de sjablonen in de Prompt Library (opent in een nieuw tabblad)')
  })

  for (const [naam, smal] of [['desktop', false], ['telefoon', true]]) {
    it(`is weg zodra er berichten zijn (${naam})`, async () => {
      scherm(smal)
      chat.messages = [
        { id: 1, role: 'user', content: 'Hoeveel mbo-studenten?', done: true },
        { id: 2, role: 'assistant', content: 'Er zijn er 518.940.', tools: [], done: true },
      ]
      await toon(chatPagina({ promptLibraryBaseUrl: BASIS }))
      expect(container.querySelector('.chat-welcome')).toBeNull()
      expect(tips()).toHaveLength(0)
      expect(tipLinks()).toHaveLength(0)
    })
  }

  it('staat er niet met een ongeldig adres', async () => {
    await toon(chatPagina({ promptLibraryBaseUrl: 'javascript:alert(1)' }))
    expect(tips()).toHaveLength(0)
  })
})

describe('Meer van Npuls in de voettekst (#1325)', () => {
  it('staat er niet zonder adres', async () => {
    await toon(createElement(HomePage, { promptLibraryBaseUrl: '' }))
    expect(container.querySelector('footer')).not.toBeNull()
    expect(blok()).toBeNull()
    expect(container.textContent).not.toContain('Meer van Npuls')
  })

  it('staat met adres in de voettekst: een kop en een lijst met één link naar de library', async () => {
    await toon(createElement(HomePage, { promptLibraryBaseUrl: BASIS }))
    const footer = container.querySelector('footer')
    expect(footer.contains(blok())).toBe(true)
    const kop = blok().querySelector('h2')
    expect(kop.textContent).toBe('Meer van Npuls')
    expect(blok().getAttribute('aria-labelledby')).toBe(kop.id)
    const items = blok().querySelectorAll('ul > li')
    expect(items).toHaveLength(1)
    const link = items[0].querySelector('a')
    expect(link.textContent).toBe('Prompt Library: prompts voor het onderwijs')
    expect(link.getAttribute('href')).toBe('https://prompts.example.nl/')
    expect(link.getAttribute('target')).toBe('_blank')
    expect(link.getAttribute('rel')).toBe('noopener noreferrer')
    expect(link.getAttribute('aria-label')).toBe('Prompt Library: prompts voor het onderwijs (opent in een nieuw tabblad)')
  })
})
