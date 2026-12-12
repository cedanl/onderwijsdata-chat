// @vitest-environment jsdom
// #1662: een koude lading van /chat deed drie rondgangen na elkaar: /api/auth/status, dan /api/auth/user, en pas daarna
// de chunk van ChatPage. Nu gaat het gebruikersverzoek met een bewaard token meteen mee naast de statuscheck, en haalt
// de browser de chunk van de route waarop de pagina opent bij het laden van App.jsx. Wat het gebruikersantwoord
// betekent (een 401 beëindigt de sessie) volgt nog steeds pas na de statuscheck.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { STORAGE_TOKEN, STORAGE_USERINFO } from '../constants'

vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const APP_TEST = { timeout: 20000 }
const response = (status, body = {}) => ({ status, ok: status >= 200 && status < 300, json: async () => body })

let root
let container

// Een /api/auth/status die pas antwoordt als de test dat zegt, zodat te zien is wat er al wegging.
function fetchMetWachtendeStatus(antwoorden = {}) {
  let geefStatus
  const status = new Promise(resolve => { geefStatus = resolve })
  const fetch = vi.fn(async (url) => {
    if (url === '/api/auth/status') return status
    if (url in antwoorden) return antwoorden[url]()
    if (url === '/api/config') return response(200, {})
    if (url === '/api/instellingen') return response(200, [])
    return response(404)
  })
  return { fetch, geefStatus: (body) => act(async () => { geefStatus(response(200, body)) }) }
}

const urls = (fetch) => fetch.mock.calls.map(([url]) => url)

async function render(fetch) {
  vi.stubGlobal('fetch', fetch)
  const { default: App } = await import('../App')
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(App)) })
}

beforeEach(() => {
  localStorage.clear()
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
  window.history.replaceState({}, '', '/')
})

afterEach(async () => {
  await act(async () => { root?.unmount() })
  root = null
  container?.remove()
  delete window.matchMedia
  localStorage.clear()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('auth-verzoeken bij het laden (#1662)', () => {
  it('vraagt met een bewaard token /api/auth/user al terwijl /api/auth/status nog loopt', APP_TEST, async () => {
    localStorage.setItem(STORAGE_TOKEN, 'tok-1')
    const { fetch, geefStatus } = fetchMetWachtendeStatus({ '/api/auth/user': () => response(200, { name: 'Anna' }) })
    await render(fetch)

    expect(urls(fetch)).toContain('/api/auth/status')
    expect(fetch).toHaveBeenCalledWith('/api/auth/user', { headers: { Authorization: 'Bearer tok-1' } })
    expect(container.textContent).toContain('wordt geladen')

    await geefStatus({ required: true, oidc_enabled: true })

    expect(urls(fetch).filter(u => u === '/api/auth/user')).toHaveLength(1)
    expect(container.textContent).toContain('Anna')
    expect(container.querySelector('input[type="password"]')).toBeNull()
  })

  it('vraagt zonder token geen gebruiker, ook niet na de statuscheck', APP_TEST, async () => {
    const { fetch, geefStatus } = fetchMetWachtendeStatus()
    await render(fetch)
    expect(urls(fetch)).not.toContain('/api/auth/user')

    await geefStatus({ required: true, oidc_enabled: true })

    expect(urls(fetch)).not.toContain('/api/auth/user')
    expect(container.querySelector('input[type="password"]')).not.toBeNull()
  })

  it('een 401 op het vroege verzoek beëindigt de sessie pas als de statuscheck een login vraagt', APP_TEST, async () => {
    localStorage.setItem(STORAGE_TOKEN, 'tok-1')
    localStorage.setItem(STORAGE_USERINFO, '{"name":"Anna"}')
    const { fetch, geefStatus } = fetchMetWachtendeStatus({ '/api/auth/user': () => response(401) })
    await render(fetch)
    expect(localStorage.getItem(STORAGE_TOKEN)).toBe('tok-1')

    await geefStatus({ required: true, oidc_enabled: true })

    expect(localStorage.getItem(STORAGE_TOKEN)).toBeNull()
    expect(container.querySelector('input[type="password"]')).not.toBeNull()
  })

  it('laat het token staan als er geen login nodig is, ook bij een 401 op het vroege verzoek', APP_TEST, async () => {
    localStorage.setItem(STORAGE_TOKEN, 'tok-1')
    const { fetch, geefStatus } = fetchMetWachtendeStatus({ '/api/auth/user': () => response(401) })
    await render(fetch)

    await geefStatus({ required: false, oidc_enabled: false })

    expect(localStorage.getItem(STORAGE_TOKEN)).toBe('tok-1')
    expect(container.querySelector('input[type="password"]')).toBeNull()
  })
})

describe('de chunk van de route bij het laden van App.jsx (#1662)', () => {
  afterEach(() => {
    vi.doUnmock('../pages/ChatPage')
    vi.resetModules()
  })

  async function laadAppOp(pad) {
    vi.resetModules()
    const geladen = vi.fn()
    vi.doMock('../pages/ChatPage', () => {
      geladen()
      return { default: function ChatStub() { return null } }
    })
    window.history.replaceState({}, '', pad)
    await import('../App')
    // De import() van de preload is async: wacht tot de mock-module geëvalueerd is, niet op de klok.
    await vi.waitFor(() => { if (pad === '/chat') expect(geladen).toHaveBeenCalled() })
    return geladen
  }

  it('haalt de chunk van ChatPage op /chat al vóór het renderen en vóór de auth-check', APP_TEST, async () => {
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    const geladen = await laadAppOp('/chat')
    expect(geladen).toHaveBeenCalledTimes(1)
    expect(fetch).not.toHaveBeenCalled()
  })

  it('laat de chunk van ChatPage liggen op een andere route', APP_TEST, async () => {
    const geladen = await laadAppOp('/')
    await act(async () => {})
    expect(geladen).not.toHaveBeenCalled()
  })
})
