// @vitest-environment jsdom
// #1666: de tokenverversing draait na elke manier van inloggen (ook het wachtwoordformulier zonder herladen) en
// overleeft een tijdelijke fout (netwerk, 5xx): elke minuut een nieuwe poging zolang het token geldt. Een 401 of 404
// plant niets meer, en een oude timer ververst nooit het token van een sessie die al voorbij is (#499).
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import App from '../App'
import { startTokenRefresh, stopTokenRefresh, endSession, clearToken, onSessionEnded, REFRESH_RETRY_MS } from '../auth'
import { STORAGE_TOKEN } from '../constants'

vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const APP_TEST = { timeout: 20000 }
const MINUUT = 60 * 1000
const UUR = 60 * MINUUT

const response = (status, body = {}) => ({ status, ok: status >= 200 && status < 300, json: async () => body })

// Zelfde vorm als core.auth.make_token: base64url("<naam>|<start>|<verloop in s>").<handtekening>.
const serverToken = (naam, verlooptOverMs) => {
  const start = Math.floor(Date.now() / 1000)
  const exp = Math.floor((Date.now() + verlooptOverMs) / 1000)
  return btoa(`${naam}|${start}|${exp}`).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '') + '.sig'
}

const refreshCalls = (fetch) => fetch.mock.calls.filter(([url]) => url === '/api/auth/refresh')
const refreshedTokens = (fetch) => refreshCalls(fetch).map(([, init]) => JSON.parse(init.body).token)

// Laat de timers lopen en de beloftes daarna afhandelen (de fetch is async).
const advance = async (ms) => { await vi.advanceTimersByTimeAsync(ms) }

let ended
let unsubscribe

beforeEach(() => {
  localStorage.clear()
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] })
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  ended = vi.fn()
  unsubscribe = onSessionEnded(ended)
})

afterEach(() => {
  stopTokenRefresh()
  unsubscribe()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

function login(token) {
  localStorage.setItem(STORAGE_TOKEN, token)
  startTokenRefresh(token)
}

describe('startTokenRefresh', () => {
  it('ververst vijf minuten voor het verlopen en plant dan het nieuwe token in', async () => {
    const oud = serverToken('anna', 8 * UUR)
    const nieuw = serverToken('anna', 16 * UUR)
    const fetch = vi.fn(async () => response(200, { token: nieuw, user: { name: 'Anna' } }))
    vi.stubGlobal('fetch', fetch)
    login(oud)

    await advance(8 * UUR - 5 * MINUUT - 1000)
    expect(refreshCalls(fetch)).toEqual([])
    await advance(1000)
    expect(refreshedTokens(fetch)).toEqual([oud])
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe(nieuw)

    await advance(8 * UUR)
    expect(refreshedTokens(fetch)).toEqual([oud, nieuw])
  })

  it.each([
    ['een netwerkfout', async () => { throw new TypeError('Failed to fetch') }],
    ['een 500', async () => response(500)],
    ['een 503', async () => response(503)],
  ])('probeert het na %s elke minuut opnieuw, met hetzelfde token, tot het lukt', async (_, fout) => {
    const oud = serverToken('anna', 8 * UUR)
    const nieuw = serverToken('anna', 16 * UUR)
    const fetch = vi.fn(fout)
    vi.stubGlobal('fetch', fetch)
    login(oud)

    await advance(8 * UUR - 5 * MINUUT)
    expect(refreshedTokens(fetch)).toEqual([oud])
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe(oud)
    expect(ended).not.toHaveBeenCalled()

    await advance(REFRESH_RETRY_MS - 1000)
    expect(refreshCalls(fetch)).toHaveLength(1)
    await advance(1000)
    expect(refreshedTokens(fetch)).toEqual([oud, oud])

    fetch.mockImplementation(async () => response(200, { token: nieuw }))
    await advance(REFRESH_RETRY_MS)
    expect(refreshedTokens(fetch)).toEqual([oud, oud, oud])
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe(nieuw)

    // Na de gelukte poging staat het volgende token weer ingepland, niet nog een herhaling van het oude.
    await advance(REFRESH_RETRY_MS)
    expect(refreshCalls(fetch)).toHaveLength(3)
    // Nu 8 u - 2 min na de start; het nieuwe token verloopt na 16 u en wordt 5 minuten ervoor ververst.
    await advance(8 * UUR - 3 * MINUUT - 1000)
    expect(refreshCalls(fetch)).toHaveLength(3)
    await advance(1000)
    expect(refreshedTokens(fetch)).toEqual([oud, oud, oud, nieuw])
  })

  it('stopt met opnieuw proberen zodra het token verlopen is', async () => {
    const token = serverToken('anna', 10 * MINUUT)
    const verloopt = Date.now() + 10 * MINUUT
    const momenten = []
    const fetch = vi.fn(async () => { momenten.push(Date.now()); return response(500) })
    vi.stubGlobal('fetch', fetch)
    login(token)

    await advance(UUR)
    expect(momenten.length).toBeGreaterThan(1)
    expect(momenten.every(t => t < verloopt)).toBe(true)
    const aantal = momenten.length
    await advance(UUR)
    expect(momenten).toHaveLength(aantal)
  })

  it('beëindigt de sessie bij een 401 en plant niets meer', async () => {
    const token = serverToken('anna', 8 * UUR)
    const fetch = vi.fn(async () => response(401))
    vi.stubGlobal('fetch', fetch)
    login(token)

    await advance(8 * UUR - 5 * MINUUT)
    expect(refreshCalls(fetch)).toHaveLength(1)
    expect(localStorage.getItem(STORAGE_TOKEN)).toBeNull()
    expect(ended).toHaveBeenCalledTimes(1)
    await advance(24 * UUR)
    expect(refreshCalls(fetch)).toHaveLength(1)
  })

  it('plant niets meer bij een 404 (geen OIDC)', async () => {
    const token = serverToken('anna', 8 * UUR)
    const fetch = vi.fn(async () => response(404))
    vi.stubGlobal('fetch', fetch)
    login(token)

    await advance(24 * UUR)
    expect(refreshCalls(fetch)).toHaveLength(1)
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe(token)
    expect(ended).not.toHaveBeenCalled()
  })

  it('ververst na uitloggen niets meer met het oude token', async () => {
    const token = serverToken('anna', 8 * UUR)
    const fetch = vi.fn(async () => response(200, { token: serverToken('anna', 16 * UUR) }))
    vi.stubGlobal('fetch', fetch)
    login(token)

    clearToken()
    await advance(24 * UUR)
    expect(refreshCalls(fetch)).toEqual([])
    expect(localStorage.getItem(STORAGE_TOKEN)).toBeNull()
  })

  it('stopt de herhaling als de sessie elders eindigt (een 401 op een andere aanroep)', async () => {
    const token = serverToken('anna', 8 * UUR)
    const fetch = vi.fn(async () => response(502))
    vi.stubGlobal('fetch', fetch)
    login(token)

    await advance(8 * UUR - 5 * MINUUT)
    expect(refreshCalls(fetch)).toHaveLength(1)
    endSession()
    await advance(UUR)
    expect(refreshCalls(fetch)).toHaveLength(1)
  })

  it('laat na een tweede login één timer lopen, met het nieuwe token', async () => {
    const eerste = serverToken('anna', 8 * UUR)
    const tweede = serverToken('bert', 9 * UUR)
    const fetch = vi.fn(async () => response(503))
    vi.stubGlobal('fetch', fetch)
    login(eerste)
    await advance(UUR)
    login(tweede)

    await advance(8 * UUR - 5 * MINUUT)
    expect(refreshedTokens(fetch)).toEqual([tweede])
    await advance(3 * REFRESH_RETRY_MS)
    expect(refreshedTokens(fetch)).toEqual([tweede, tweede, tweede, tweede])
  })

  it('plant geen herhaling met het oude token als een nieuwe login komt terwijl de poging loopt', async () => {
    const eerste = serverToken('anna', 8 * UUR)
    const tweede = serverToken('bert', 16 * UUR)
    let antwoord
    const fetch = vi.fn(() => new Promise(resolve => { antwoord = resolve }))
    vi.stubGlobal('fetch', fetch)
    login(eerste)

    await advance(8 * UUR - 5 * MINUUT)
    expect(refreshedTokens(fetch)).toEqual([eerste])
    login(tweede)
    antwoord(response(500))
    await advance(10 * MINUUT)
    expect(refreshedTokens(fetch)).toEqual([eerste])
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe(tweede)
  })
})

describe('App: inloggen met het wachtwoordformulier', () => {
  let root
  let container

  function serve(token) {
    const fetch = vi.fn(async (url) => {
      if (url === '/api/auth/status') return response(200, { required: true, oidc_enabled: true })
      if (url === '/api/auth/login') return response(200, { token, user: 'anna' })
      if (url === '/api/auth/refresh') return response(500)
      if (url === '/api/instellingen') return response(200, [])
      if (url.startsWith('/api/workbooks')) return response(200, [])
      return response(200, {})
    })
    vi.stubGlobal('fetch', fetch)
    return fetch
  }

  function type(selector, value) {
    const input = container.querySelector(selector)
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, value)
    input.dispatchEvent(new Event('input', { bubbles: true }))
  }

  async function renderEnLogIn() {
    window.matchMedia = q => ({ matches: false, media: q })
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
    await act(async () => { root.render(createElement(App)) })
    await act(async () => { await advance(0) })
    expect(container.querySelector('#login-username')).not.toBeNull()
    act(() => {
      type('#login-username', 'anna')
      type('#login-password', 'geheim')
    })
    await act(async () => { container.querySelector('button[type="submit"]').click() })
    await act(async () => { await advance(0) })
    expect(container.querySelector('#login-username')).toBeNull()
  }

  afterEach(() => {
    act(() => root.unmount())
    container.remove()
    delete window.matchMedia
  })

  it('start de verversing na inloggen zonder herladen, en herhaalt een mislukte poging', APP_TEST, async () => {
    const token = serverToken('anna', 8 * UUR)
    const fetch = serve(token)
    await renderEnLogIn()
    expect(refreshCalls(fetch)).toEqual([])

    await act(async () => { await advance(8 * UUR - 5 * MINUUT) })
    expect(refreshedTokens(fetch)).toEqual([token])
    await act(async () => { await advance(REFRESH_RETRY_MS) })
    expect(refreshedTokens(fetch)).toEqual([token, token])
  })

  it('start de verversing bij het laden ook als de gebruikersinfo even faalt', APP_TEST, async () => {
    const token = serverToken('anna', 8 * UUR)
    localStorage.setItem(STORAGE_TOKEN, token)
    const fetch = serve(token)
    fetch.mockImplementation(async (url) => {
      if (url === '/api/auth/status') return response(200, { required: true, oidc_enabled: true })
      if (url === '/api/auth/user') return response(503)
      if (url === '/api/auth/refresh') return response(200, { token: serverToken('anna', 16 * UUR) })
      if (url === '/api/instellingen') return response(200, [])
      if (url.startsWith('/api/workbooks')) return response(200, [])
      return response(200, {})
    })
    window.matchMedia = q => ({ matches: false, media: q })
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
    await act(async () => { root.render(createElement(App)) })
    await act(async () => { await advance(0) })
    expect(container.querySelector('#login-username')).toBeNull()

    await act(async () => { await advance(8 * UUR - 5 * MINUUT) })
    expect(refreshedTokens(fetch)).toEqual([token])
  })

  it('ververst na uitloggen niets meer', APP_TEST, async () => {
    const token = serverToken('anna', 8 * UUR)
    const fetch = serve(token)
    await renderEnLogIn()

    const uitloggen = [...container.querySelectorAll('button')].find(b => b.textContent.trim() === 'Uitloggen')
    await act(async () => { uitloggen.click() })
    await act(async () => { await advance(24 * UUR) })
    expect(refreshCalls(fetch)).toEqual([])
  })
})
