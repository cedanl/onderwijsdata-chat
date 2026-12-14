// @vitest-environment jsdom
// #1622: lukt het laden van de gesprekkenlijst niet, dan zegt de zijbalk dat, met "Opnieuw proberen"; een lokale kopie
// blijft eronder staan. Een lege lijst en het einde van de sessie geven geen melding (#507).
import { describe, it, expect, afterEach, beforeEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'

const api = vi.hoisted(() => ({ fetchConversations: null }))
vi.mock('../api', async importOriginal => ({
  ...await importOriginal(),
  fetchWorkbooks: vi.fn().mockResolvedValue([]),
  putWorkbook: vi.fn().mockResolvedValue({}),
  deleteWorkbookApi: vi.fn().mockResolvedValue({}),
  fetchConversations: (...args) => api.fetchConversations(...args),
  putConversation: vi.fn().mockResolvedValue({}),
  renameConversationApi: vi.fn().mockResolvedValue({}),
  deleteConversationApi: vi.fn().mockResolvedValue({}),
  fetchSettingsConfig: vi.fn().mockResolvedValue({}),
}))
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))
// Stabiel zoals in de app: een nieuwe addToast per render zou het laadeffect bij elke render opnieuw starten.
const chat = vi.hoisted(() => ({ waarde: null }))
vi.mock('../hooks/useChat', () => ({
  useChat: () => (chat.waarde ??= {
    messages: [], busy: false, rejectedDraft: null, clearRejectedDraft: () => {}, thinking: false,
    connected: true, resetting: false, historyDataKeys: 0, toasts: [], reportBusy: false, reportProgress: null,
    reportSpec: null, send: vi.fn(() => true), sendClarification: vi.fn(), sendSettings: vi.fn(), sendHistory: vi.fn(),
    stop: vi.fn(), generateReport: vi.fn(), cancelReport: vi.fn(), clearReport: vi.fn(), clear: vi.fn(),
    startNewConversation: vi.fn(), addToast: vi.fn(),
  }),
}))

import ChatPage from '../pages/ChatPage'
import { STORAGE_CONVERSATIONS, STORAGE_TOKEN } from '../constants'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }
window.matchMedia ??= q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

let root
let container

async function render() {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(MemoryRouter, null, createElement(ChatPage, { user: 'tester' }))) })
}

const SERVER = () => Object.assign(new Error('API 500'), { status: 500 })
const zijbalk = () => container.querySelector('aside.chat-sidebar')
const melding = () => [...zijbalk().querySelectorAll('[role="alert"]')].find(el => el.textContent.includes('gesprekken laden'))
const opnieuw = () => [...(melding()?.querySelectorAll('button') ?? [])].find(b => b.textContent === 'Opnieuw proberen')

beforeEach(() => {
  localStorage.setItem(STORAGE_TOKEN, 'token-1')
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  localStorage.clear()
})

describe('gesprekkenlijst laadt niet (#1622)', () => {
  it('zegt het onder "Eerdere gesprekken", met Opnieuw proberen', async () => {
    api.fetchConversations = vi.fn().mockRejectedValue(SERVER())
    await render()
    expect(melding().textContent).toContain('De gesprekken laden nu niet.')
    expect(opnieuw()).toBeDefined()
    const kop = [...zijbalk().querySelectorAll('h2')].find(h => h.textContent === 'Eerdere gesprekken')
    expect(kop).toBeDefined()
  })

  it('houdt de lokale kopie onder de melding', async () => {
    localStorage.setItem(STORAGE_CONVERSATIONS, JSON.stringify([{ id: 'c1', title: 'Studenten HU', timestamp: Date.now() }]))
    api.fetchConversations = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'))
    await render()
    expect(melding()).toBeDefined()
    expect(zijbalk().textContent).toContain('Studenten HU')
  })

  it('haalt de lijst opnieuw op en haalt de melding weg als dat lukt', async () => {
    api.fetchConversations = vi.fn().mockRejectedValue(SERVER())
    await render()
    api.fetchConversations = vi.fn().mockResolvedValue([{ id: 'c2', title: 'Uitval mbo', timestamp: Date.now() }])
    await act(async () => { opnieuw().click() })
    expect(api.fetchConversations).toHaveBeenCalledTimes(1)
    expect(melding()).toBeUndefined()
    expect(zijbalk().textContent).toContain('Uitval mbo')
  })

  it('geeft bij een lege lijst geen melding', async () => {
    api.fetchConversations = vi.fn().mockResolvedValue([])
    await render()
    expect(melding()).toBeUndefined()
  })

  it('geeft na het einde van de sessie geen melding (#507)', async () => {
    api.fetchConversations = vi.fn().mockImplementation(async () => {
      localStorage.removeItem(STORAGE_TOKEN)
      throw Object.assign(new Error('Unauthorized'), { status: 401 })
    })
    await render()
    expect(melding()).toBeUndefined()
  })
})
