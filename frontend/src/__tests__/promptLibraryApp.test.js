// @vitest-environment jsdom
// #1324, #1325: App leest het adres van de Prompt Library uit /api/config en geeft het aan de startpagina en de chat.
// Een mislukte of onvolledige config geeft geen adres, dus geen verwijzing.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import App from '../App'

vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }

const APP_TEST = { timeout: 20000 }
let root
let container

const response = (status, body) => ({ ok: status < 400, status, json: async () => body })

function serve(config) {
  vi.stubGlobal('fetch', vi.fn(async (url) => {
    if (url === '/api/config') return config()
    if (url === '/api/auth/status') return response(200, { required: false })
    if (url === '/api/instellingen') return response(200, [])
    if (url.startsWith('/api/workbooks')) return response(200, [])
    return response(200, {})
  }))
}

async function wachtOp(klaar) {
  for (let i = 0; i < 100 && !klaar(); i++) {
    await act(async () => { await new Promise(resolve => setTimeout(resolve, 10)) })
  }
}

async function render(path) {
  window.history.replaceState({}, '', path)
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(App)) })
  await wachtOp(() => container.querySelector('.navbar'))
}

const voetLink = () => container.querySelector('.home-meer-npuls a')
const chatLink = () => container.querySelector('.prompt-library-tip a')

beforeEach(() => {
  localStorage.clear()
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
})
afterEach(async () => {
  await act(async () => { root?.unmount() })
  container?.remove()
  delete window.matchMedia
  localStorage.clear()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('adres van de Prompt Library uit /api/config', () => {
  it('geeft het adres aan de voettekst van de startpagina', APP_TEST, async () => {
    serve(() => response(200, { prompt_library_base_url: 'https://prompts.example.nl' }))
    await render('/')
    await wachtOp(voetLink)
    expect(voetLink().getAttribute('href')).toBe('https://prompts.example.nl/')
  })

  it('geeft het adres aan de lege chat', APP_TEST, async () => {
    serve(() => response(200, { prompt_library_base_url: 'https://prompts.example.nl' }))
    await render('/chat')
    await wachtOp(chatLink)
    expect(chatLink().getAttribute('href')).toBe('https://prompts.example.nl/?tag=tag%3AEDUdata')
  })

  const LEEG = {
    'een mislukte /api/config': () => { throw new TypeError('Failed to fetch') },
    'een config zonder het veld': () => response(200, {}),
    'een leeg adres': () => response(200, { prompt_library_base_url: '' }),
  }
  for (const [naam, config] of Object.entries(LEEG)) {
    it(`toont geen verwijzing bij ${naam}`, APP_TEST, async () => {
      serve(config)
      await render('/')
      await wachtOp(() => container.querySelector('footer'))
      expect(container.querySelector('footer')).not.toBeNull()
      expect(container.querySelector('.home-meer-npuls')).toBeNull()
    })
  }
})
