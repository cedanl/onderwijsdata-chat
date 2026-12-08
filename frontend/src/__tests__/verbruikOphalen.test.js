// @vitest-environment jsdom
// De stand van het tokenbudget in de chat (#1463): uit het event `usage` en, na een herverbinding of als het tabblad
// weer zichtbaar wordt (een vraag in een ander tabblad), uit GET /api/usage. fetch is nagebootst.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { useChat } from '../hooks/useChat'
import { BACKOFF_DELAYS } from '../socketHealth'
import { FakeWebSocket } from './fakeWebSocket'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

let root
let chat
// Wat GET /api/usage nu antwoordt: een stand, of null voor 204.
let antwoord

const stand = (percentage, extra = {}) => ({
  periode: 'dag', percentage, vragen_over: Math.floor((100 - percentage) / 2), reset: 'morgen', dag: percentage, maand: 5,
  melding: null, ...extra,
})
const verbruikVragen = () => fetch.mock.calls.filter(([url]) => url === '/api/usage').length

async function mount() {
  function Harness() {
    chat = useChat()
    return null
  }
  root = createRoot(document.createElement('div'))
  await act(async () => { root.render(createElement(Harness)) })
}

function zichtbaarheid(waarde) {
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => waarde })
  document.dispatchEvent(new Event('visibilitychange'))
}

beforeEach(() => {
  vi.useFakeTimers()
  localStorage.clear()
  FakeWebSocket.reset()
  globalThis.WebSocket = FakeWebSocket
  antwoord = null
  vi.stubGlobal('fetch', vi.fn(async url => {
    if (url !== '/api/usage') return { ok: false, status: 503, json: async () => ({}) }
    return antwoord === null
      ? { ok: true, status: 204, json: async () => { throw new Error('geen body') } }
      : { ok: true, status: 200, json: async () => antwoord }
  }))
})

afterEach(() => {
  if (root) act(() => root.unmount())
  root = null
  delete document.visibilityState
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('de stand uit de chatverbinding (#1463)', () => {
  it('volgt het event usage', async () => {
    await mount()
    await act(async () => { FakeWebSocket.last.open() })
    await act(async () => { FakeWebSocket.last.emit({ type: 'usage', ...stand(62) }) })
    expect(chat.verbruik).toMatchObject({ periode: 'dag', percentage: 62, vragenOver: 19 })
    await act(async () => { FakeWebSocket.last.emit({ type: 'usage', ...stand(81) }) })
    expect(chat.verbruik.percentage).toBe(81)
  })

  it('blijft leeg voor een gast: geen event, en 204 bij het ophalen', async () => {
    await mount()
    await act(async () => { FakeWebSocket.last.open() })
    expect(chat.verbruik).toBeNull()
    await act(async () => { zichtbaarheid('visible') })
    expect(verbruikVragen()).toBe(1)
    expect(chat.verbruik).toBeNull()
  })
})

describe('de stand via GET /api/usage (#1463)', () => {
  it('haalt hem niet bij het laden: de verbinding stuurt hem bij het openen', async () => {
    antwoord = stand(40)
    await mount()
    await act(async () => { FakeWebSocket.last.open() })
    expect(verbruikVragen()).toBe(0)
  })

  it('haalt hem opnieuw na een herverbinding', async () => {
    await mount()
    await act(async () => { FakeWebSocket.last.open() })
    const voor = verbruikVragen()
    antwoord = stand(70)
    await act(async () => { FakeWebSocket.last.finishClose(1006) })
    await act(async () => { vi.advanceTimersByTime(BACKOFF_DELAYS[0]) })
    await act(async () => { FakeWebSocket.last.open() })
    expect(verbruikVragen()).toBe(voor + 1)
    expect(chat.verbruik.percentage).toBe(70)
  })

  it('haalt hem als het tabblad weer zichtbaar wordt, na vragen in een ander tabblad', async () => {
    await mount()
    await act(async () => { FakeWebSocket.last.open() })
    const voor = verbruikVragen()
    antwoord = stand(90)
    await act(async () => { zichtbaarheid('hidden') })
    expect(verbruikVragen()).toBe(voor)
    await act(async () => { zichtbaarheid('visible') })
    expect(verbruikVragen()).toBe(voor + 1)
    expect(chat.verbruik.percentage).toBe(90)
  })

  it('laat een trage fetch geen nieuwere stand uit de verbinding overschrijven', async () => {
    let klaar
    await mount()
    await act(async () => { FakeWebSocket.last.open() })
    fetch.mockImplementationOnce(() => new Promise(resolve => { klaar = resolve }))
    await act(async () => { zichtbaarheid('visible') })
    await act(async () => { FakeWebSocket.last.emit({ type: 'usage', ...stand(55) }) })
    await act(async () => { klaar({ ok: true, status: 200, json: async () => stand(10) }) })
    expect(chat.verbruik.percentage).toBe(55)
  })

  it('houdt de vorige stand als het ophalen mislukt', async () => {
    await mount()
    await act(async () => { FakeWebSocket.last.open() })
    await act(async () => { FakeWebSocket.last.emit({ type: 'usage', ...stand(30) }) })
    fetch.mockImplementationOnce(async () => { throw new TypeError('netwerk weg') })
    await act(async () => { zichtbaarheid('visible') })
    expect(chat.verbruik.percentage).toBe(30)
  })

  it('kijkt na middernacht UTC opnieuw als het budget op is', async () => {
    vi.setSystemTime(new Date(Date.UTC(2026, 11, 8, 23, 0, 0)))
    await mount()
    await act(async () => { FakeWebSocket.last.open() })
    await act(async () => { FakeWebSocket.last.emit({ type: 'usage', ...stand(100, { vragen_over: 0 }) }) })
    const voor = verbruikVragen()
    antwoord = stand(0)
    await act(async () => { vi.advanceTimersByTime(60 * 60 * 1000 + 5000) })
    expect(verbruikVragen()).toBe(voor + 1)
    expect(chat.verbruik.percentage).toBe(0)
  })
})
