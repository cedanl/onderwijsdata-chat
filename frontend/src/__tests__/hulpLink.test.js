// @vitest-environment jsdom
// #1697: vanuit de app kom je bij de veelgestelde vragen op de docs-site. Een "Hulp"-link in de chat-voet op desktop, de
// voet van de startpagina en beide telefoonmenu's, en een regel in de lege chat naast de Prompt Library-tip.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'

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
import Nav from '../components/Nav'
import HulpLink, { HulpTip } from '../components/HulpLink'
import { NavSlotContext } from '../navSlot'
import { DOCS_SITE_URL, FAQ_URL, NIEUW_TABBLAD } from '../hulp'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }

const FAQ = 'https://cedanl.github.io/onderwijsdata-chat/product/faq/'
const PL = 'https://prompts.example.nl'

let root
let container

function scherm(smal) {
  window.matchMedia = q => ({ matches: smal && q === '(max-width: 1024px)', media: q, addEventListener() {}, removeEventListener() {} })
}

async function toon(element) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(MemoryRouter, { initialEntries: ['/chat'] }, element)) })
}

const klik = async el => { await act(async () => { el.dispatchEvent(new MouseEvent('click', { bubbles: true })) }) }
const knop = naam => container.querySelector(`button[aria-label="${naam}"]`)
const faqLinks = (binnen = container) => [...binnen.querySelectorAll('a')].filter(a => a.getAttribute('href') === FAQ)
const hulpRegels = () => [...container.querySelectorAll('p')].filter(p => p.textContent === 'Hoe werkt het? Veelgestelde vragen')

// Elke Hulp-link: naar de FAQ, in een nieuw tabblad zonder opener of referrer, met het pijltje en een naam die het zegt.
function verwachtHulpLink(link, tekst = 'Hulp') {
  expect(link.getAttribute('href')).toBe(FAQ)
  expect(link.getAttribute('target')).toBe('_blank')
  expect(link.getAttribute('rel')).toBe('noopener noreferrer')
  expect(link.getAttribute('aria-label').endsWith(NIEUW_TABBLAD)).toBe(true)
  expect(link.getAttribute('aria-label').startsWith(tekst)).toBe(true)
  expect(link.textContent).toBe(tekst)
  expect(link.querySelector('svg.extern-icoon')).not.toBeNull()
}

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

describe('het adres van de veelgestelde vragen', () => {
  it('is de FAQ-pagina op de docs-site', () => {
    expect(FAQ_URL).toBe(FAQ)
    expect(FAQ_URL.startsWith(DOCS_SITE_URL)).toBe(true)
    expect(NIEUW_TABBLAD).toBe('(opent in een nieuw tabblad)')
  })
  // De catalogus-links in het bronnenoverzicht bouwen op DOCS_SITE_URL; dataSourcesModal.test.js controleert hun adres.
})

describe('HulpLink', () => {
  it('neemt de className van de plek over', async () => {
    await toon(createElement(HulpLink, { className: 'sources-link' }))
    const [link] = faqLinks()
    verwachtHulpLink(link)
    expect(link.className).toBe('sources-link')
  })
})

describe('Hulp in de voet', () => {
  it('staat in de chat-disclaimer op desktop', async () => {
    await toon(createElement(ChatPage, { settings: {}, user: 'gast' }))
    const disclaimer = container.querySelector('.chat-disclaimer')
    const links = faqLinks(disclaimer)
    expect(links).toHaveLength(1)
    verwachtHulpLink(links[0])
    expect(links[0].className).toBe('disclaimer-link')
  })

  it('staat in de voet van de startpagina, bij de andere voetlinks', async () => {
    await toon(createElement(HomePage, {}))
    const footer = container.querySelector('footer')
    const links = faqLinks(footer)
    expect(links).toHaveLength(1)
    verwachtHulpLink(links[0])
    expect(links[0].className).toBe('sources-link')
  })
})

describe('Hulp in de telefoonmenu\'s', () => {
  it('staat in het menu van de navbar', async () => {
    await toon(createElement(Nav, { user: 'tester', onLogout: vi.fn(), dashboardsEnabled: true }))
    await klik(knop('Menu'))
    const links = faqLinks(container.querySelector('#navbar-menu'))
    expect(links).toHaveLength(1)
    verwachtHulpLink(links[0])
    expect(links[0].classList.contains('navbar-menu-item')).toBe(true)
  })

  it('staat in het ⋯-menu van de chat', async () => {
    scherm(true)
    function Pagina() {
      const [slot, setSlot] = useState(null)
      return createElement(
        'div', null,
        createElement(Nav, { user: 'tester', slotRef: setSlot }),
        createElement(NavSlotContext.Provider, { value: slot }, createElement(ChatPage, { settings: {}, user: 'tester' })),
      )
    }
    await toon(createElement(Pagina))
    await klik(knop('Meer acties'))
    const links = faqLinks(container.querySelector('#navbar-meer-menu'))
    expect(links).toHaveLength(1)
    verwachtHulpLink(links[0])
    expect(links[0].classList.contains('navbar-menu-item')).toBe(true)
  })
})

describe('Hulp in de lege chat', () => {
  it('toont de regel met dezelfde externe-linkcue', async () => {
    await toon(createElement(HulpTip))
    const [regel] = hulpRegels()
    const link = regel.querySelector('a')
    expect(link.getAttribute('href')).toBe(FAQ)
    expect(link.getAttribute('target')).toBe('_blank')
    expect(link.getAttribute('rel')).toBe('noopener noreferrer')
    expect(link.getAttribute('aria-label')).toBe(`Veelgestelde vragen ${NIEUW_TABBLAD}`)
    expect(link.querySelector('.extern-woord svg.extern-icoon')).not.toBeNull()
  })

  for (const [naam, smal] of [['desktop (zijbalk)', false], ['telefoon (welkomstblok)', true]]) {
    for (const [adres, plBase] of [['met', PL], ['zonder', '']]) {
      it(`staat precies één keer op ${naam}, ${adres} Prompt Library-adres`, async () => {
        scherm(smal)
        await toon(createElement(ChatPage, { settings: {}, user: 'gast', promptLibraryBaseUrl: plBase }))
        expect(hulpRegels()).toHaveLength(1)
        const plek = smal ? '.chat-welcome' : '.chat-sidebar'
        expect(container.querySelector(plek).contains(hulpRegels()[0])).toBe(true)
        if (plBase) {
          // Direct na de Prompt Library-tip.
          expect(hulpRegels()[0].previousElementSibling.classList.contains('prompt-library-tip')).toBe(true)
        }
      })
    }
  }

  it('is weg zodra er berichten zijn', async () => {
    chat.messages = [
      { id: 1, role: 'user', content: 'Hoeveel mbo-studenten?', done: true },
      { id: 2, role: 'assistant', content: 'Er zijn er 518.940.', tools: [], done: true },
    ]
    await toon(createElement(ChatPage, { settings: {}, user: 'gast' }))
    expect(hulpRegels()).toHaveLength(0)
  })
})
