// @vitest-environment jsdom
// AI Act art. 50 lid 1 (docs/compliance/ai-act-art-50.md): vóór de eerste vraag ziet de gebruiker dat hij met een
// AI-assistent praat, op een breed scherm en op een telefoon. De disclaimer onder het invoerveld staat op een smal
// scherm niet (`!narrowScreen`), dus de melding hangt daar niet van af.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { AI_MELDING } from '../constants'
import { NARROW_SCREEN } from '../hooks/useMediaQuery'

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

globalThis.IS_REACT_ACT_ENVIRONMENT = true
window.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} }

let root
let container

// `smal`: elke media query voor een smal scherm klopt, zoals op een telefoon van 390 px.
async function render(smal) {
  window.matchMedia = q => ({ matches: smal && q === NARROW_SCREEN, media: q, addEventListener() {}, removeEventListener() {} })
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(ChatPage, { settings: {}, user: 'gast' })) })
}

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  chat.messages = []
})

describe('de AI-melding in een lege chat', () => {
  for (const [scherm, smal] of [['breed scherm', false], ['telefoon', true]]) {
    it(`staat er vóór de eerste vraag, op een ${scherm}`, async () => {
      await render(smal)
      const melding = container.querySelector('.chat-welcome .ai-melding')
      expect(melding).not.toBeNull()
      expect(melding.getAttribute('role')).toBe('note')
      expect(melding.textContent).toContain(AI_MELDING)
      expect(melding.textContent).toMatch(/AI-assistent/)
    })
  }

  it('noemt de AI-assistent in gewone taal', () => {
    expect(AI_MELDING).toMatch(/^Je praat met een AI-assistent\./)
  })
})
