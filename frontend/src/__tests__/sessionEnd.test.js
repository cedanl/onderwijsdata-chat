// @vitest-environment jsdom
// #480: a token the server no longer accepts (expired or tampered) ends the session in one
// place: token and user cache gone, login screen shown. Only an explicit 401 counts.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { endSession, onSessionEnded, fetchUserInfo, refreshAuthToken, checkSession } from '../auth'
import { FakeWebSocket as SluitendeSocket } from './fakeWebSocket'
import { fetchWorkbooks, downloadDataCsv, fetchSettingsConfig } from '../api'
import { useChat } from '../hooks/useChat'
import App from '../App'
import { STORAGE_TOKEN } from '../constants'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const USERINFO = 'userInfo'
const response = (status, body = {}) => ({ status, ok: status >= 200 && status < 300, json: async () => body })

let ended
let unsubscribe

beforeEach(() => {
  localStorage.clear()
  ended = vi.fn()
  unsubscribe = onSessionEnded(ended)
})

afterEach(() => {
  unsubscribe()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

function logIn(token = 'tok') {
  localStorage.setItem(STORAGE_TOKEN, token)
  localStorage.setItem(USERINFO, JSON.stringify({ name: 'Anna' }))
}

const loggedOut = () => localStorage.getItem(STORAGE_TOKEN) === null && localStorage.getItem(USERINFO) === null

// Password-only mode (CHAT_USERS, no OIDC): /api/auth/user is not registered, the session check is (#499).
const passwordOnly = async (url) => response(url === '/api/auth/session' ? 401 : 404)

describe('endSession', () => {
  it('clears token and user info and tells each subscriber once', () => {
    logIn()
    endSession()
    expect(loggedOut()).toBe(true)
    expect(ended).toHaveBeenCalledTimes(1)
  })

  it('no longer calls a subscriber that unsubscribed', () => {
    unsubscribe()
    endSession()
    expect(ended).not.toHaveBeenCalled()
  })
})

describe('fetchUserInfo', () => {
  beforeEach(() => {
    logIn()
    vi.spyOn(console, 'warn').mockImplementation(() => {})
  })

  it('ends the session on 401', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => response(401)))
    expect(await fetchUserInfo('tok')).toBeNull()
    expect(loggedOut()).toBe(true)
    expect(ended).toHaveBeenCalledTimes(1)
  })

  it.each([
    ['404 (no OIDC endpoint)', async () => response(404)],
    ['500', async () => response(500)],
    ['a network error', async () => { throw new TypeError('Failed to fetch') }],
  ])('keeps the token on %s', async (_, answer) => {
    vi.stubGlobal('fetch', vi.fn(answer))
    expect(await fetchUserInfo('tok')).toBeNull()
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe('tok')
    expect(ended).not.toHaveBeenCalled()
  })

  it('leaves a newer session alone when an old token gets a 401', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => response(401)))
    await fetchUserInfo('old')
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe('tok')
    expect(ended).not.toHaveBeenCalled()
  })
})

describe('refreshAuthToken', () => {
  beforeEach(() => {
    logIn()
    vi.spyOn(console, 'warn').mockImplementation(() => {})
  })

  it('ends the session on 401', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => response(401)))
    expect(await refreshAuthToken('tok')).toBeNull()
    expect(loggedOut()).toBe(true)
    expect(ended).toHaveBeenCalledTimes(1)
  })

  it('keeps the token on 404 and has nothing to retry (no OIDC)', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => response(404)))
    expect(await refreshAuthToken('tok')).toBeNull()
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe('tok')
    expect(ended).not.toHaveBeenCalled()
  })

  // #1666: a passing failure asks for another try instead of giving up the session.
  it.each([
    ['500', async () => response(500)],
    ['503', async () => response(503)],
    ['a network error', async () => { throw new TypeError('Failed to fetch') }],
  ])('keeps the token and asks for a retry on %s', async (_, answer) => {
    vi.stubGlobal('fetch', vi.fn(answer))
    expect(await refreshAuthToken('tok')).toEqual({ retry: true })
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe('tok')
    expect(ended).not.toHaveBeenCalled()
  })
})

describe('checkSession', () => {
  it('asks the server with the stored token and ends the session on 401', async () => {
    logIn()
    const fetch = vi.fn(async () => response(401))
    vi.stubGlobal('fetch', fetch)
    await checkSession()
    expect(fetch).toHaveBeenCalledWith('/api/auth/session', { headers: { Authorization: 'Bearer tok' } })
    expect(loggedOut()).toBe(true)
    expect(ended).toHaveBeenCalledTimes(1)
  })

  it.each([
    ['204', async () => response(204)],
    ['200', async () => response(200, { name: 'Anna' })],
    ['404', async () => response(404)],
    ['503', async () => response(503)],
    ['a network error', async () => { throw new TypeError('Failed to fetch') }],
  ])('ignores %s', async (_, answer) => {
    logIn()
    vi.stubGlobal('fetch', vi.fn(answer))
    await checkSession()
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe('tok')
    expect(ended).not.toHaveBeenCalled()
  })

  it('does not ask without a token', async () => {
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    await checkSession()
    expect(fetch).not.toHaveBeenCalled()
  })

  it('ends the session in password-only mode, where the user endpoint does not exist (#499)', async () => {
    logIn()
    const fetch = vi.fn(passwordOnly)
    vi.stubGlobal('fetch', fetch)
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    await checkSession()
    expect(loggedOut()).toBe(true)
    expect(ended).toHaveBeenCalledTimes(1)
    expect(fetch).not.toHaveBeenCalledWith('/api/auth/user', expect.anything())
    expect(setItem).not.toHaveBeenCalledWith(USERINFO, expect.anything())
  })
})

describe('api 401', () => {
  it('ends the session for a protected call made with a token, and still throws', async () => {
    logIn()
    vi.stubGlobal('fetch', vi.fn(async () => response(401)))
    await expect(fetchWorkbooks()).rejects.toMatchObject({ message: 'Unauthorized', status: 401 })
    expect(loggedOut()).toBe(true)
    expect(ended).toHaveBeenCalledTimes(1)
  })

  it('also ends it for the CSV download', async () => {
    logIn()
    vi.stubGlobal('fetch', vi.fn(async () => response(401)))
    await expect(downloadDataCsv('k')).rejects.toMatchObject({ status: 401 })
    expect(ended).toHaveBeenCalledTimes(1)
  })

  it('has nothing to end without a token', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => response(401)))
    await expect(fetchWorkbooks()).rejects.toMatchObject({ status: 401 })
    expect(ended).not.toHaveBeenCalled()
  })

  it('ends it once when parallel calls all get a 401', async () => {
    logIn()
    vi.stubGlobal('fetch', vi.fn(async () => response(401)))
    await Promise.allSettled([fetchWorkbooks(), fetchWorkbooks(), fetchWorkbooks()])
    expect(ended).toHaveBeenCalledTimes(1)
  })

  it.each([403, 404, 500])('keeps the session on %i', async (status) => {
    logIn()
    vi.stubGlobal('fetch', vi.fn(async () => response(status)))
    await expect(fetchWorkbooks()).rejects.toThrow()
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe('tok')
    expect(ended).not.toHaveBeenCalled()
  })
})

// #607: with login on, /api/settings/config needs a token like the other /api routes.
describe('fetchSettingsConfig', () => {
  it('sends the stored token as a Bearer header', async () => {
    logIn('tok')
    const config = { models: [], default_model: 'm' }
    const fetch = vi.fn(async () => response(200, config))
    vi.stubGlobal('fetch', fetch)
    expect(await fetchSettingsConfig()).toEqual(config)
    expect(fetch).toHaveBeenCalledWith('/api/settings/config', {
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer tok' },
    })
  })

  it('ends the session on 401', async () => {
    logIn()
    vi.stubGlobal('fetch', vi.fn(async () => response(401)))
    await expect(fetchSettingsConfig()).rejects.toMatchObject({ status: 401 })
    expect(loggedOut()).toBe(true)
    expect(ended).toHaveBeenCalledTimes(1)
  })
})

class FakeWebSocket {
  static OPEN = 1
  static last = null
  constructor() {
    this.readyState = FakeWebSocket.OPEN
    FakeWebSocket.last = this
  }
  send() {}
  close() {}
}

describe.each([
  ['useChat', () => useChat()],
])('%s socket refused', (_, useHook) => {
  let root
  let fetch

  function Harness() {
    useHook()
    return null
  }

  beforeEach(async () => {
    vi.useFakeTimers()
    vi.stubGlobal('WebSocket', FakeWebSocket)
    fetch = vi.fn(async () => response(401))
    vi.stubGlobal('fetch', fetch)
    logIn()
    root = createRoot(document.createElement('div'))
    await act(async () => { root.render(createElement(Harness)) })
  })

  afterEach(() => {
    act(() => root.unmount())
    vi.useRealTimers()
  })

  const close = (ws, code) => act(async () => { ws.onclose({ code }) })

  it('asks the server when the socket closes without ever opening', async () => {
    await close(FakeWebSocket.last, 1006)
    expect(fetch).toHaveBeenCalledWith('/api/auth/session', { headers: { Authorization: 'Bearer tok' } })
    expect(loggedOut()).toBe(true)
    expect(ended).toHaveBeenCalledTimes(1)
  })

  it('ends the session in password-only mode as well (#499)', async () => {
    fetch.mockImplementation(passwordOnly)
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    await close(FakeWebSocket.last, 1006)
    expect(loggedOut()).toBe(true)
    expect(ended).toHaveBeenCalledTimes(1)
    expect(fetch).not.toHaveBeenCalledWith('/api/auth/user', expect.anything())
    expect(setItem).not.toHaveBeenCalledWith(USERINFO, expect.anything())
  })

  it('keeps the token and retries when the probe is no 401', async () => {
    fetch.mockImplementation(async () => { throw new TypeError('Failed to fetch') })
    const ws = FakeWebSocket.last
    await close(ws, 1006)
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe('tok')
    await act(async () => { vi.advanceTimersByTime(1000) })
    expect(FakeWebSocket.last).not.toBe(ws)
  })

  it('does not ask when an open connection drops', async () => {
    const ws = FakeWebSocket.last
    await act(async () => { ws.onopen() })
    await close(ws, 1006)
    expect(fetch).not.toHaveBeenCalled()
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe('tok')
  })
})

describe('useChat close code 4001', () => {
  it('ends the session without asking the server', async () => {
    vi.stubGlobal('WebSocket', FakeWebSocket)
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    logIn()
    function Harness() {
      useChat()
      return null
    }
    const root = createRoot(document.createElement('div'))
    await act(async () => { root.render(createElement(Harness)) })
    await act(async () => { FakeWebSocket.last.onclose({ code: 4001 }) })
    expect(loggedOut()).toBe(true)
    expect(ended).toHaveBeenCalledTimes(1)
    expect(fetch).not.toHaveBeenCalled()
    act(() => root.unmount())
  })

  // De server toetst het token van de socket vóór elke vraag opnieuw (#786). Ververste de app het intussen (OIDC),
  // dan is de sessie niet voorbij: opnieuw verbinden met het nieuwe token.
  it('reconnects with a token refreshed since the socket opened, and ends the session when that one is refused too', async () => {
    vi.stubGlobal('WebSocket', FakeWebSocket)
    vi.stubGlobal('fetch', vi.fn())
    logIn('oud')
    function Harness() {
      useChat()
      return null
    }
    const root = createRoot(document.createElement('div'))
    await act(async () => { root.render(createElement(Harness)) })
    const eerste = FakeWebSocket.last
    localStorage.setItem(STORAGE_TOKEN, 'ververst')

    await act(async () => { eerste.onclose({ code: 4001 }) })

    expect(FakeWebSocket.last).not.toBe(eerste)
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe('ververst')
    expect(ended).not.toHaveBeenCalled()

    await act(async () => { FakeWebSocket.last.onclose({ code: 4001 }) })

    expect(loggedOut()).toBe(true)
    expect(ended).toHaveBeenCalledTimes(1)
    act(() => root.unmount())
  })
})

// #1667: na een geslaagde verversing droeg de socket nog het oude token. De server weigert dat vóór de eerste vraag na
// het verlopen (4001); de app verbond dan wel opnieuw, maar de vraag was weg ("De verbinding viel weg …"). Nu zet de chat
// de socket stil over op het nieuwe token, zodra er geen run of rapport loopt.
describe('useChat na een tokenverversing', () => {
  let root
  let hook

  const bearer = (ws) => ws.protocols?.[1]
  const verbindingViel = () => hook.messages.some(m => /De verbinding viel weg/.test(m.content || ''))

  async function mount() {
    SluitendeSocket.reset()
    vi.stubGlobal('WebSocket', SluitendeSocket)
    function Harness() {
      hook = useChat()
      return null
    }
    root = createRoot(document.createElement('div'))
    await act(async () => { root.render(createElement(Harness)) })
    await act(async () => { SluitendeSocket.last.open() })
    return SluitendeSocket.last
  }

  // Een echte verversing via refreshAuthToken: de server geeft een nieuw token terug.
  async function ververs(oud, nieuw) {
    vi.stubGlobal('fetch', vi.fn(async () => response(200, { token: nieuw, user: { name: 'Anna' } })))
    await act(async () => { await refreshAuthToken(oud) })
  }

  async function beantwoord(ws, vraag, antwoord) {
    let weg
    await act(async () => { weg = hook.send(vraag) })
    expect(weg).toBe(true)
    expect(ws.sent).toContainEqual(expect.objectContaining({ action: 'message', content: vraag }))
    await act(async () => {
      ws.emit({ type: 'message_start' })
      ws.emit({ type: 'text_delta', content: antwoord })
      ws.emit({ type: 'message_end' })
    })
  }

  afterEach(() => {
    act(() => root.unmount())
  })

  it('verbindt stil opnieuw met het nieuwe token, en een vraag na het verlopen van het oude krijgt een antwoord', async () => {
    logIn('oud')
    const oud = await mount()
    expect(bearer(oud)).toBe('oud')

    await ververs('oud', 'nieuw')

    const nieuw = SluitendeSocket.last
    expect(nieuw).not.toBe(oud)
    expect(bearer(nieuw)).toBe('nieuw')
    expect(oud.readyState).toBe(SluitendeSocket.CLOSING)
    expect(SluitendeSocket.live()).toEqual([nieuw])
    await act(async () => { nieuw.open() })
    expect(hook.connected).toBe(true)

    // De server weigert het oude token (4001), te laat voor de socket die al vervangen is: dat telt niet meer.
    await act(async () => { oud.finishClose(4001) })
    expect(ended).not.toHaveBeenCalled()
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe('nieuw')

    await beantwoord(nieuw, 'Hoeveel studenten telt het mbo?', 'Ruim een half miljoen.')
    expect(verbindingViel()).toBe(false)
    expect(hook.messages.at(-1)).toMatchObject({ role: 'assistant', content: 'Ruim een half miljoen.' })
    expect(SluitendeSocket.instances).toHaveLength(2)
  })

  it('wacht met overzetten tot de lopende run klaar is', async () => {
    logIn('oud')
    const oud = await mount()
    await act(async () => { hook.send('Hoeveel studenten telt het hbo?') })
    await act(async () => { oud.emit({ type: 'message_start' }) })

    await ververs('oud', 'nieuw')

    expect(SluitendeSocket.last).toBe(oud)
    expect(oud.readyState).toBe(SluitendeSocket.OPEN)

    await act(async () => {
      oud.emit({ type: 'text_delta', content: 'Bijna een half miljoen.' })
      oud.emit({ type: 'message_end' })
    })

    const nieuw = SluitendeSocket.last
    expect(nieuw).not.toBe(oud)
    expect(bearer(nieuw)).toBe('nieuw')
    expect(hook.messages.at(-1)).toMatchObject({ role: 'assistant', content: 'Bijna een half miljoen.' })
    expect(verbindingViel()).toBe(false)
  })

  it('wacht ook tot een rapport klaar is', async () => {
    logIn('oud')
    const oud = await mount()
    await act(async () => { hook.generateReport('Anna') })
    await act(async () => { oud.emit({ type: 'report_generating' }) })

    await ververs('oud', 'nieuw')
    expect(SluitendeSocket.last).toBe(oud)

    await act(async () => { oud.emit({ type: 'report_ready', spec: { titel: 'Rapport' } }) })
    expect(SluitendeSocket.last).toBe(oud)  // het rapport staat open: dat hoort bij deze serversessie

    await act(async () => { hook.clearReport() })
    expect(SluitendeSocket.last).not.toBe(oud)
    expect(bearer(SluitendeSocket.last)).toBe('nieuw')
  })

  it('verbindt niet opnieuw als de verversing mislukt', async () => {
    logIn('oud')
    const oud = await mount()
    vi.stubGlobal('fetch', vi.fn(async () => response(503)))
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    await act(async () => { await refreshAuthToken('oud') })
    expect(SluitendeSocket.instances).toEqual([oud])
  })
})

describe('App', () => {
  let root
  let container

  function serve({ required, user }) {
    const fetch = vi.fn(async (url) => {
      if (url === '/api/auth/status') return response(200, { required, oidc_enabled: false })
      if (url === '/api/auth/user') return user
      if (url === '/api/instellingen') return response(200, [])
      return response(200, {})
    })
    vi.stubGlobal('fetch', fetch)
    return fetch
  }

  async function render() {
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
    await act(async () => { root.render(createElement(App)) })
  }

  beforeEach(() => {
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    window.matchMedia = q => ({ matches: false, media: q })
  })

  afterEach(() => {
    act(() => root.unmount())
    container.remove()
    delete window.matchMedia
  })

  const loginForm = () => container.querySelector('#login-username')
  const logoutButton = (within = container) =>
    [...within.querySelectorAll('button')].find(b => b.textContent.trim() === 'Uitloggen')
  const logoutCalls = (fetch) => fetch.mock.calls.filter(([url]) => url === '/api/auth/logout')

  it('shows the login page when the stored token is refused', async () => {
    logIn('tampered')
    const fetch = serve({ required: true, user: response(401) })
    await render()
    expect(fetch).toHaveBeenCalledWith('/api/auth/user', { headers: { Authorization: 'Bearer tampered' } })
    expect(loginForm()).not.toBeNull()
    expect(container.querySelector('nav')).toBeNull()
    expect(container.textContent).not.toContain('Uitloggen')
    expect(loggedOut()).toBe(true)
    // The server refused the token, so there is nothing left to revoke: no logout (#479).
    expect(logoutCalls(fetch)).toEqual([])
  })

  it('keeps the stored-user fallback when the user endpoint does not exist', async () => {
    logIn()
    serve({ required: true, user: response(404) })
    await render()
    expect(loginForm()).toBeNull()
    expect(container.textContent).toContain('Anna')
    expect(container.textContent).toContain('Uitloggen')
  })

  it('goes to the login page when the session ends while using the app', async () => {
    logIn()
    const fetch = serve({ required: true, user: response(200, { name: 'Anna' }) })
    await render()
    expect(container.textContent).toContain('Anna')
    await act(async () => { endSession() })
    expect(loginForm()).not.toBeNull()
    expect(container.textContent).not.toContain('Anna')
    // The server already refused the token; ending the session sends no logout (#479).
    expect(fetch).not.toHaveBeenCalledWith('/api/auth/logout', expect.anything())
  })

  // #499: the login screen says why the app asked to log in again.
  const sessionNotice = () => container.querySelector('[role="status"]')?.textContent

  it('explains on the login page that the session expired when the server refused the token (#499)', async () => {
    logIn('tampered')
    serve({ required: true, user: response(401) })
    await render()
    expect(sessionNotice()).toBe('Je sessie is verlopen. Log opnieuw in.')
  })

  it('explains it as well when the session ends while using the app (#499)', async () => {
    logIn()
    serve({ required: true, user: response(200, { name: 'Anna' }) })
    await render()
    expect(container.textContent).not.toContain('sessie is verlopen')
    await act(async () => { endSession() })
    expect(sessionNotice()).toBe('Je sessie is verlopen. Log opnieuw in.')
  })

  it('shows no expiry notice after an explicit logout (#499)', async () => {
    logIn('tok')
    serve({ required: true, user: response(200, { name: 'Anna' }) })
    await render()
    await act(async () => { logoutButton().click() })
    expect(loginForm()).not.toBeNull()
    expect(container.textContent).not.toContain('sessie is verlopen')
  })

  it('closes the settings dialog when the session ends (#499)', async () => {
    logIn()
    serve({ required: true, user: response(200, { name: 'Anna' }) })
    await render()
    await act(async () => { container.querySelector('button[title="Instellingen"]').click() })
    expect(container.querySelector('[role="dialog"]')).not.toBeNull()
    await act(async () => { endSession() })
    expect(container.querySelector('[role="dialog"]')).toBeNull()
  })

  // #479: the token is read before it is cleared, otherwise nothing gets revoked.
  it('revokes the stored token on the server when the user logs out', async () => {
    logIn('tok')
    const fetch = serve({ required: true, user: response(200, { name: 'Anna' }) })
    await render()
    await act(async () => { logoutButton().click() })
    expect(logoutCalls(fetch)).toEqual([
      ['/api/auth/logout', { method: 'POST', headers: { Authorization: 'Bearer tok' } }],
    ])
    expect(loginForm()).not.toBeNull()
    expect(loggedOut()).toBe(true)
  })

  // The dialog has its own logout button (the navbar hides one up to 1024px); it must revoke too.
  it('revokes the stored token once when the user logs out from the settings dialog', async () => {
    logIn('tok')
    const fetch = serve({ required: true, user: response(200, { name: 'Anna' }) })
    await render()
    await act(async () => { container.querySelector('button[title="Instellingen"]').click() })
    const dialog = container.querySelector('[role="dialog"]')
    await act(async () => { logoutButton(dialog).click() })
    expect(logoutCalls(fetch)).toEqual([
      ['/api/auth/logout', { method: 'POST', headers: { Authorization: 'Bearer tok' } }],
    ])
    expect(loginForm()).not.toBeNull()
    expect(loggedOut()).toBe(true)
  })

  it('shows the guest without login when no login is required', async () => {
    serve({ required: false })
    await render()
    expect(loginForm()).toBeNull()
    expect(container.textContent).toContain('gast')
    expect(ended).not.toHaveBeenCalled()
  })
})
