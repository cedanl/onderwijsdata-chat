// @vitest-environment jsdom
// #1691: een vervolgvraag-knop laat zien dat hij de vraag in het invoerveld zet en niet verstuurt (#364). Na de klik
// staat onder het veld "Pas de vraag aan of druk op Enter" met een knop "Wis", en een schermlezer hoort één keer dat
// de vraag in het invoerveld staat.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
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

const chat = vi.hoisted(() => ({ messages: [], busy: false, send: null }))
vi.mock('../hooks/useChat', () => ({
  useChat: () => ({
    messages: chat.messages, busy: chat.busy, rejectedDraft: null, clearRejectedDraft: () => {}, thinking: false,
    connected: true, resetting: false, historyDataKeys: 0, toasts: [], reportBusy: false, reportProgress: null,
    reportSpec: null, send: chat.send, sendClarification: vi.fn(), sendSettings: vi.fn(), sendHistory: vi.fn(),
    stop: vi.fn(), generateReport: vi.fn(), cancelReport: vi.fn(), clearReport: vi.fn(), clear: vi.fn(),
    startNewConversation: vi.fn(), addToast: vi.fn(),
  }),
}))

import ChatPage, { Message } from '../pages/ChatPage'
import Composer, { VERVOLG_HINT, VERVOLG_MELDING } from '../components/Composer'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }
window.matchMedia ??= q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

const VRAAG = 'Welke instellingen trekken de meeste eerstejaars?'
const antwoord = { id: 2, role: 'assistant', content: 'Antwoord.', tools: [], done: true, vervolgvragen: [VRAAG] }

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
  chat.send = vi.fn(() => true)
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

const knopMetNaam = naam => [...container.querySelectorAll('button')].find(b => b.getAttribute('aria-label') === naam)
const hint = () => container.querySelector('.vervolg-hint')
const melding = () => container.querySelector('.vervolg-melding')

describe('de vervolgvraag-knop (#1691)', () => {
  it('heeft een eigen vorm met een pijl en de naam "Zet in het invoerveld: <vraag>"', async () => {
    await render(createElement(Message, { msg: antwoord, onSend: vi.fn(), onVervolgvraag: vi.fn(), busy: false }))
    const knop = knopMetNaam(`Zet in het invoerveld: ${VRAAG}`)
    expect(knop).toBeTruthy()
    expect(knop.className).toContain('vervolg-btn')
    expect(knop.querySelector('svg[aria-hidden="true"]')).toBeTruthy()
    // De zichtbare tekst blijft de vraag (label in name, WCAG 2.5.3).
    expect(knop.textContent).toBe(VRAAG)
  })

  it('laat de starters die versturen in hun vorm van nu', async () => {
    const msg = { id: 1, role: 'assistant', content: 'Voorbeelden:', done: true, starterQuestions: [VRAAG] }
    await render(createElement(Message, { msg, onSend: vi.fn(), busy: false }))
    const knop = container.querySelector('button.suggested-btn')
    expect(knop.className).toBe('suggested-btn')
    expect(knop.hasAttribute('aria-label')).toBe(false)
    expect(knop.querySelector('svg')).toBeNull()
  })
})

describe('na een klik op een vervolgvraag (#1691)', () => {
  async function klikVervolgvraag() {
    chat.messages = [{ id: 1, role: 'user', content: 'Vraag 1', done: true }, antwoord]
    await render(createElement(ChatPage, { settings: {}, user: 'gast' }))
    const textarea = container.querySelector('textarea.chat-input')
    expect(hint()).toBeNull()
    await act(async () => knopMetNaam(`Zet in het invoerveld: ${VRAAG}`).click())
    return textarea
  }

  it('staat de vraag in het veld, met de hint en een knop Wis eronder, en gaat er niets uit (#364)', async () => {
    const textarea = await klikVervolgvraag()
    expect(textarea.value).toBe(VRAAG)
    expect(hint().textContent).toContain(VERVOLG_HINT)
    expect(VERVOLG_HINT).toBe('Pas de vraag aan of druk op Enter')
    expect([...hint().querySelectorAll('button')].map(b => b.textContent)).toEqual(['Wis'])
    expect(chat.send).not.toHaveBeenCalled()
  })

  it('verdwijnt de hint bij versturen', async () => {
    const textarea = await klikVervolgvraag()
    await act(async () => {
      textarea.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
    })
    expect(chat.send).toHaveBeenCalledTimes(1)
    expect(chat.send.mock.calls[0][0]).toBe(VRAAG)
    expect(hint()).toBeNull()
    expect(melding().textContent).toBe('')
  })

  it('maakt Wis het veld leeg, haalt de hint weg en zet de focus in het veld', async () => {
    const textarea = await klikVervolgvraag()
    await act(async () => hint().querySelector('button').click())
    expect(textarea.value).toBe('')
    expect(hint()).toBeNull()
    expect(document.activeElement).toBe(textarea)
    expect(chat.send).not.toHaveBeenCalled()
  })

  it('verdwijnt de hint zodra de gebruiker de vraag aanpast', async () => {
    const textarea = await klikVervolgvraag()
    await typ(textarea, `${VRAAG} In het mbo?`)
    expect(hint()).toBeNull()
  })

  it('hoort een schermlezer één melding dat de vraag in het invoerveld staat', async () => {
    await klikVervolgvraag()
    const regio = melding()
    expect(regio.getAttribute('aria-live')).toBe('polite')
    expect(regio.textContent).toBe(VERVOLG_MELDING)
    expect(VERVOLG_MELDING).toMatch(/invoerveld/)
    // De zichtbare hint is geen tweede live regio: anders klonk de melding twee keer.
    expect(hint().closest('[aria-live]')).toBeNull()
    expect(hint().querySelector('[aria-live], [role="status"]')).toBeNull()
    const metMelding = [...container.querySelectorAll('[aria-live]')].filter(r => r.textContent.includes('invoerveld'))
    expect(metMelding).toEqual([regio])
  })
})

describe('Composer: de live regio staat er al voor de klik', () => {
  it('is gemount en leeg zonder ingevulde vraag (#532)', async () => {
    await render(createElement(Composer, {
      hasMessages: true, connected: true, busy: false, models: [], selectedModel: '', onModelChange: () => {},
      onStop: () => {}, onSubmit: () => true, max: MAX_MESSAGE_CHARS, rejectedDraft: null, clearRejectedDraft: () => {},
    }))
    expect(melding().getAttribute('aria-live')).toBe('polite')
    expect(melding().textContent).toBe('')
    expect(hint()).toBeNull()
  })
})
