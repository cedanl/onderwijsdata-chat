// @vitest-environment jsdom
// #1583, #1690: op desktop staan in een lege chat voorbeeldvragen als kaarten onder het welkom, met de categorie als
// klein label, uit dezelfde suggestionsFor als de zijbalk (#447, #956); geen vraag staat twee keer in beeld. Op een
// telefoon verandert er niets. De placeholder van een lege chat op desktop komt uit suggestionsFor(sector).
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { personalizeQuestion, startvragen, suggestionsFor } from '../suggestions'
import { SECTOREN, SUGGESTED } from '../constants'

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

const chat = vi.hoisted(() => ({ messages: [], send: null }))
vi.mock('../hooks/useChat', () => ({
  useChat: () => ({
    messages: chat.messages, busy: false, rejectedDraft: null, clearRejectedDraft: () => {}, thinking: false,
    connected: true, resetting: false, historyDataKeys: 0, toasts: [], reportBusy: false, reportProgress: null,
    reportSpec: null, send: chat.send, sendClarification: vi.fn(), sendSettings: vi.fn(), sendHistory: vi.fn(),
    stop: vi.fn(), generateReport: vi.fn(), cancelReport: vi.fn(), clearReport: vi.fn(), clear: vi.fn(),
    startNewConversation: vi.fn(), addToast: vi.fn(),
  }),
}))

import ChatPage from '../pages/ChatPage'
import { PLACEHOLDER_COMPACT } from '../components/Composer'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }

// Een venster van `breedte` px: (max-width) en (min-width) volgen die breedte, de rest (thema, beweging) niet.
function venster(breedte) {
  window.matchMedia = q => {
    const max = /\(max-width:\s*(\d+)px\)/.exec(q)
    const min = /\(min-width:\s*(\d+)px\)/.exec(q)
    const matches = max ? breedte <= Number(max[1]) : min ? breedte >= Number(min[1]) : false
    return { matches, media: q, addEventListener() {}, removeEventListener() {} }
  }
}

let root
let container

async function render(props = {}) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(ChatPage, { settings: {}, user: 'gast', ...props })) })
}

beforeEach(() => {
  localStorage.clear()
  chat.messages = []
  chat.send = vi.fn(() => true)
  venster(1440)
})

afterEach(() => {
  if (root) act(() => root.unmount())
  container?.remove()
  root = null
  container = null
})

const kaarten = () => [...container.querySelectorAll('.chat-welcome .startkaart')]
const kaartVraag = k => k.querySelector('.startkaart-vraag').textContent
const zijbalk = () => container.querySelector('aside.chat-sidebar')
const placeholder = () => container.querySelector('textarea.chat-input').getAttribute('placeholder')

// Klapt elke categorie in de zijbalk open en geeft alle vragen die daar dan te zien zijn.
async function zijbalkVragen() {
  for (const knop of zijbalk().querySelectorAll('.suggested-category-btn')) {
    await act(async () => knop.click())
  }
  return [...zijbalk().querySelectorAll('.suggested-btn')].map(b => b.textContent)
}

describe('startvragen', () => {
  it('neemt de eerste vraag van elke categorie uit suggestionsFor, zonder vragen die op een bron wachten', () => {
    for (const sector of [...SECTOREN, null]) {
      for (const profiel of [true, false]) {
        const vragen = startvragen(sector, { profiel })
        const categorieen = suggestionsFor(sector, { profiel })
        expect(vragen.length).toBeGreaterThanOrEqual(3)
        expect(vragen.length).toBeLessThanOrEqual(4)
        for (const { category, vraag } of vragen) {
          expect(categorieen.find(c => c.category === category).questions[0]).toBe(vraag)
        }
      }
    }
  })

  it('geeft dezelfde kaarten voor en na /api/config: de kaarten verspringen niet als de bronnen binnenkomen', () => {
    const alles = { financien: true, wo_personeel: true, studiekeuze: true }
    expect(startvragen('wo', { profiel: true, bronnen: alles })).toEqual(startvragen('wo', { profiel: true }))
    const bronvragen = SUGGESTED.flatMap(c => c.questions).filter(q => q.bron).map(q => q.tekst)
    for (const sector of [...SECTOREN, null]) {
      for (const { vraag } of startvragen(sector, { profiel: true, bronnen: alles })) expect(bronvragen).not.toContain(vraag)
    }
  })
})

describe('de lege chat op desktop (#1583, #1690)', () => {
  it('toont minstens drie voorbeeldvragen als knoppen onder het welkom, met de categorie als label erboven', async () => {
    await render()
    const welkom = container.querySelector('.chat-welcome')
    const groep = welkom.querySelector('.startkaarten')
    expect(groep.getAttribute('role')).toBe('group')
    expect(groep.getAttribute('aria-label')).toBe('Voorbeeldvragen')
    // Onder de welkomsttekst.
    expect(welkom.querySelector('p').compareDocumentPosition(groep) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(kaarten().length).toBeGreaterThanOrEqual(3)
    for (const kaart of kaarten()) {
      expect(kaart.tagName).toBe('BUTTON')
      const [label, vraag] = kaart.children
      expect(label.className).toBe('startkaart-categorie')
      expect(vraag.className).toBe('startkaart-vraag')
    }
    expect(kaarten().map(k => ({ category: k.querySelector('.startkaart-categorie').textContent, vraag: kaartVraag(k) })))
      .toEqual(startvragen(null, { profiel: false }))
  })

  it('toont zonder profiel (Overslaan) alleen vragen die voor elke sector gelden', async () => {
    await render()
    const algemeen = suggestionsFor(null, { profiel: false }).flatMap(c => c.questions)
    for (const kaart of kaarten()) expect(algemeen).toContain(kaartVraag(kaart))
    for (const vraag of kaarten().map(kaartVraag)) expect(vraag).not.toMatch(/onze instelling/)
  })

  it('volgt de sector en het profiel, net als de zijbalk', async () => {
    await render({ sector: 'hbo', settings: { instelling: 'Hogeschool Utrecht' } })
    const verwacht = startvragen('hbo', { profiel: true }).map(k => personalizeQuestion(k.vraag, 'Hogeschool Utrecht'))
    expect(kaarten().map(kaartVraag)).toEqual(verwacht)
    expect(kaarten().map(kaartVraag).join(' ')).not.toMatch(/\bmbo/)
  })

  it('verstuurt bij een klik de vraag, zoals een vraag in de zijbalk', async () => {
    await render({ sector: 'mbo', settings: { instelling: 'ROC Midden Nederland' } })
    const kaart = kaarten()[1]
    await act(async () => kaart.click())
    expect(chat.send).toHaveBeenCalledTimes(1)
    expect(chat.send.mock.calls[0][0]).toBe(kaartVraag(kaart))

    // Dezelfde soort vraag uit de zijbalk gaat op dezelfde manier weg.
    await zijbalkVragen()
    await act(async () => zijbalk().querySelector('.suggested-btn').click())
    expect(chat.send).toHaveBeenCalledTimes(2)
    expect(chat.send.mock.calls[1].length).toBe(chat.send.mock.calls[0].length)
  })

  it('toont geen vraag tegelijk in het midden en in de zijbalk', async () => {
    for (const props of [{}, { sector: 'hbo', settings: { instelling: 'Hogeschool Utrecht' } }, { sector: 'wo', settings: { instelling: 'Universiteit Leiden' }, bronnen: { financien: true, wo_personeel: true, studiekeuze: true } }]) {
      await render(props)
      const midden = kaarten().map(kaartVraag)
      const zij = await zijbalkVragen()
      expect(midden.length).toBeGreaterThanOrEqual(3)
      expect(zij.length).toBeGreaterThan(0)
      expect(zij.filter(v => midden.includes(v))).toEqual([])
      act(() => root.unmount())
      container.remove()
    }
    await render()
  })

  it('zet de zijbalk terug zodra er een gesprek is: dan staan er geen kaarten meer', async () => {
    chat.messages = [{ id: 1, role: 'user', content: 'Vraag', done: true }, { id: 2, role: 'assistant', content: 'Antwoord.', done: true }]
    await render()
    expect(kaarten()).toEqual([])
    const zij = await zijbalkVragen()
    expect(zij).toEqual(suggestionsFor(null, { profiel: false }).flatMap(c => c.questions))
  })

  it('toont de kaarten ook op precies 1024 px, waar de zijbalk een lade is', async () => {
    venster(1024)
    await render()
    expect(kaarten().length).toBeGreaterThanOrEqual(3)
    // Niet daarnaast nog de categorieën van de telefoon in het midden.
    expect(container.querySelector('.chat-welcome .suggested-category-btn')).toBeNull()
  })
})

describe('de lege chat op een telefoon (390 px) blijft zoals hij was', () => {
  it('toont de categorieën in het midden en geen kaarten', async () => {
    venster(390)
    await render()
    expect(kaarten()).toEqual([])
    const midden = container.querySelector('.chat-welcome .chat-welcome-suggestions')
    expect([...midden.querySelectorAll('.suggested-category-btn')].map(b => b.textContent))
      .toEqual(suggestionsFor(null, { profiel: false }).map(c => c.category))
    expect(placeholder()).toBe(PLACEHOLDER_COMPACT)
  })
})

describe('de placeholder van een lege chat op desktop (#1690)', () => {
  const instellingen = { mbo: 'ROC Midden Nederland', hbo: 'Hogeschool Utrecht', wo: 'Universiteit Leiden' }

  for (const sector of SECTOREN) {
    it(`komt uit suggestionsFor('${sector}')`, async () => {
      const instelling = instellingen[sector]
      await render({ sector, settings: { instelling } })
      const eerste = suggestionsFor(sector, { profiel: true })[0].questions[0]
      expect(placeholder()).toBe(`Bijv.: ${personalizeQuestion(eerste, instelling)}`)
      if (sector !== 'mbo') expect(placeholder()).not.toMatch(/mbo/)
    })
  }

  it('zonder profiel komt hij uit de vragen voor elke sector', async () => {
    await render()
    expect(placeholder()).toBe(`Bijv.: ${suggestionsFor(null, { profiel: false })[0].questions[0]}`)
    expect(placeholder()).not.toMatch(/onze instelling/)
  })

  it('met een hbo-profiel staat er geen "mbo" in', async () => {
    await render({ sector: 'hbo', settings: { instelling: 'Hogeschool Utrecht' } })
    expect(placeholder()).not.toMatch(/mbo/i)
  })

  it('is in een gesprek met vragen de vervolgvraag-tekst van nu', async () => {
    chat.messages = [{ id: 1, role: 'user', content: 'Vraag', done: true }, { id: 2, role: 'assistant', content: 'Antwoord.', done: true }]
    await render({ sector: 'hbo', settings: { instelling: 'Hogeschool Utrecht' } })
    expect(placeholder()).toBe('Stel een vervolgvraag...')
  })
})
