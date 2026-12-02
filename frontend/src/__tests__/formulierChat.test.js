// @vitest-environment jsdom
// #1306, door de hele chatpagina met de echte useChat: een vage vraag krijgt één verduidelijkingsformulier. Eén
// bevestiging stuurt precies één `clarification_form` met de antwoorden van de zichtbare vragen; daarna staat het
// formulier ingeklapt met "Wijzig" zolang de server het open heeft. Wijzig stuurt hetzelfde id opnieuw en knipt het
// gesprek na het formulier af. Na herladen is een formulier dicht of verlopen. Het oude formaat blijft een kaart.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { FakeWebSocket } from './fakeWebSocket'
import { persistCurrentChat } from '../conversationStore'
import { STORAGE_CURRENT_CHAT, STORAGE_TOKEN } from '../constants'

const api = vi.hoisted(() => ({
  fetchWorkbooks: vi.fn().mockResolvedValue([]),
  putWorkbook: vi.fn().mockResolvedValue({}),
  deleteWorkbookApi: vi.fn().mockResolvedValue({}),
  fetchConversations: vi.fn().mockResolvedValue([]),
  putConversation: vi.fn().mockResolvedValue({}),
  renameConversationApi: vi.fn().mockResolvedValue({}),
  deleteConversationApi: vi.fn().mockResolvedValue({}),
  fetchSettingsConfig: vi.fn().mockResolvedValue({}),
}))
vi.mock('../api', async importOriginal => ({ ...await importOriginal(), ...api }))
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

import ChatPage from '../pages/ChatPage'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }
window.matchMedia ??= q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

const VRAAG = 'Hoeveel studenten zitten er in Utrecht?'
const FORMULIER = {
  type: 'clarification',
  id: 'a1b2c3d4e5f6',
  vragen: [
    {
      sleutel: 'scope', kop: 'Instelling of woonplaats', vraag: "Over welke 'Utrecht' gaat je vraag?",
      opties: [{ label: 'Hogeschool Utrecht', aanbevolen: true }, { label: 'Universiteit Utrecht', beschrijving: 'de wo-instelling' }],
    },
    {
      sleutel: 'sector', kop: 'Sector', vraag: 'Welk deel van het onderwijs?',
      opties: [{ label: 'Hbo', aanbevolen: true }, { label: 'Mbo' }],
    },
    {
      sleutel: 'niveau', kop: 'Niveau', vraag: 'Welke mbo-niveaus?', meerdere: true,
      opties: [{ label: 'Niveau 2' }, { label: 'Niveau 3' }, { label: 'Niveau 4', aanbevolen: true }],
      alleen_bij: { vraag: 'sector', optie: 'Mbo' },
    },
  ],
  vast: true,
}
const TEKST_VRAGEN = [
  "Over welke 'Utrecht' gaat je vraag? (Hogeschool Utrecht; Universiteit Utrecht; of anders)",
  'Welk deel van het onderwijs? (Hbo; Mbo; of anders)',
  'Welke mbo-niveaus? (Niveau 2; Niveau 3; Niveau 4; of anders)',
].join('\n')
const ANDERS_FORMULEREN = 'Anders formuleren: zet je oorspronkelijke vraag terug in het invoerveld'

let root
let container

beforeEach(() => {
  localStorage.clear()
  FakeWebSocket.reset()
  globalThis.WebSocket = FakeWebSocket
})

afterEach(async () => {
  if (root) await act(async () => root.unmount())
  container?.remove()
  root = null
})

async function openPage() {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(ChatPage, { settings: {}, user: 'gast' })) })
  const ws = FakeWebSocket.last
  await act(async () => { ws.open() })
  return { ws, textarea: container.querySelector('textarea.chat-input') }
}

async function typ(textarea, waarde) {
  const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set
  await act(async () => {
    set.call(textarea, waarde)
    textarea.dispatchEvent(new Event('input', { bubbles: true }))
  })
}

async function vraagMetFormulier(event = FORMULIER) {
  const pagina = await openPage()
  await typ(pagina.textarea, VRAAG)
  await act(async () => {
    pagina.textarea.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
  })
  await act(async () => { pagina.ws.emit(event) })
  return pagina
}

async function antwoord(ws, content) {
  await act(async () => {
    ws.emit({ type: 'message_start' })
    ws.emit({ type: 'message_end', content, bronnen: [] })
  })
}

const blok = () => container.querySelector('.formulier')
const naamVan = el => (el.getAttribute('aria-label') ?? el.closest('label')?.textContent ?? el.textContent).replace(/\s+/g, ' ').trim()
const invoer = naam => [...blok().querySelectorAll('input')].filter(i => naamVan(i) === naam)
const knop = naam => [...container.querySelectorAll('button')].find(b => naamVan(b) === naam)
const formulieren = ws => ws.sent.filter(m => m.action === 'clarification_form')
const vragen = ws => ws.sent.filter(m => ['message', 'clarification_form', 'clarification_choice'].includes(m.action))
const klik = el => act(async () => el.click())
const bevestig = () => klik(knop('Antwoorden bevestigen'))

describe('het verduidelijkingsformulier op de chatpagina (#1306)', () => {
  it('toont één formulier met per vraag een fieldset; de vervolgvraag pas bij Mbo', async () => {
    await vraagMetFormulier()
    expect(container.querySelectorAll('.formulier')).toHaveLength(1)
    expect([...blok().querySelectorAll('legend')].map(l => l.textContent)).toEqual([
      "Over welke 'Utrecht' gaat je vraag?", 'Welk deel van het onderwijs?',
    ])
    // De tekstversie van de vragen staat niet als tekst in de bubbel, alleen het formulier.
    expect(container.querySelector('.message-bubble-formulier').textContent).not.toContain('of anders')
    // Uit code (vast): geen "Antwoord van <model>".
    expect(container.querySelector('.message-model')).toBeNull()

    await klik(invoer('Mbo')[0])
    expect([...blok().querySelectorAll('legend')].map(l => l.textContent)).toContain('Welke mbo-niveaus? (meer keuzes mogelijk)')
    await klik(invoer('Hbo')[0])
    expect(blok().querySelectorAll('legend')).toHaveLength(2)
  })

  it('stuurt met één klik precies één clarification_form met de aanbevolen keuzes', async () => {
    const { ws } = await vraagMetFormulier()
    await bevestig()

    expect(formulieren(ws)).toEqual([{
      action: 'clarification_form', id: FORMULIER.id,
      antwoorden: { scope: { keuze: 'Hogeschool Utrecht' }, sector: { keuze: 'Hbo' } },
    }])
    // Het formulier is ingeklapt: geen tweede bevestiging.
    expect(knop('Antwoorden bevestigen')).toBeUndefined()
  })

  it('bevestigt met Enter (het submit-event van de form) en laat de toetsen aan de browser', async () => {
    const { ws } = await vraagMetFormulier()
    const radio = invoer('Universiteit Utrecht — de wo-instelling')[0]
    await klik(radio)
    const toets = new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })
    await act(async () => { radio.dispatchEvent(toets) })
    expect(toets.defaultPrevented).toBe(false)

    // jsdom zet Enter niet om in een submit; requestSubmit is wat de browser dan doet.
    await act(async () => blok().querySelector('form').requestSubmit())
    expect(formulieren(ws).map(f => f.antwoorden.scope)).toEqual([{ keuze: 'Universiteit Utrecht' }])
  })

  it('stuurt Anders met tekst, meerdere keuzes en de vraag met alleen_bij als die zichtbaar is', async () => {
    const { ws } = await vraagMetFormulier()
    await klik(invoer('Anders')[0])
    const veld = invoer("Anders: Over welke 'Utrecht' gaat je vraag?")[0]
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set
    await act(async () => {
      set.call(veld, '  de gemeente   Utrecht ')
      veld.dispatchEvent(new Event('input', { bubbles: true }))
    })
    await klik(invoer('Mbo')[0])
    await klik(invoer('Niveau 2')[0])

    await bevestig()
    expect(formulieren(ws)).toEqual([{
      action: 'clarification_form', id: FORMULIER.id,
      antwoorden: { scope: { anders: 'de gemeente Utrecht' }, sector: { keuze: 'Mbo' }, niveau: { keuzes: ['Niveau 2', 'Niveau 4'] } },
    }])
  })

  it('stuurt niets met een leeg Anders-veld', async () => {
    const { ws } = await vraagMetFormulier()
    await klik(invoer('Anders')[0])
    await bevestig()
    expect(formulieren(ws)).toEqual([])
    expect(blok().querySelector('form')).not.toBeNull()
  })

  it('klapt na versturen in tot een overzicht, zonder losse bubbel voor het antwoord', async () => {
    await vraagMetFormulier()
    await klik(invoer('Mbo')[0])
    await bevestig()

    expect(blok().querySelector('form')).toBeNull()
    expect([...blok().querySelectorAll('.formulier-overzicht li')].map(li => li.textContent)).toEqual([
      'Instelling of woonplaats: Hogeschool Utrecht', 'Sector: Mbo', 'Niveau: Niveau 4',
    ])
    expect(container.querySelectorAll('.message.user')).toHaveLength(1)
    expect(document.activeElement).toBe(blok())
    // Terwijl het antwoord loopt, staat Wijzig uit.
    expect(knop('Wijzig').disabled).toBe(true)
  })

  it('zet het antwoord met de tekst van de server in de geschiedenis en de opslag', async () => {
    const { ws } = await vraagMetFormulier()
    await klik(invoer('Mbo')[0])
    await bevestig()
    await antwoord(ws, 'In Utrecht …')

    const { messages } = JSON.parse(localStorage.getItem(STORAGE_CURRENT_CHAT))
    expect(messages.map(m => m.content)).toEqual([
      VRAAG, TEKST_VRAGEN, 'Instelling of woonplaats: Hogeschool Utrecht\nSector: Mbo\nNiveau: Niveau 4', 'In Utrecht …',
    ])
    expect(messages[2]).toMatchObject({
      formulierId: FORMULIER.id,
      formulierAntwoord: { scope: { keuze: 'Hogeschool Utrecht' }, sector: { keuze: 'Mbo' }, niveau: { keuzes: ['Niveau 4'] } },
    })
  })

  it('Wijzig stuurt hetzelfde id opnieuw en haalt wat na het formulier kwam weg', async () => {
    const { ws } = await vraagMetFormulier()
    await bevestig()
    await antwoord(ws, 'In het hbo in Utrecht …')
    expect(container.textContent).toContain('In het hbo in Utrecht')

    await klik(knop('Wijzig'))
    expect(invoer('Hogeschool Utrecht')[0].checked).toBe(true)
    await klik(invoer('Mbo')[0])
    await bevestig()

    expect(formulieren(ws).map(f => f.id)).toEqual([FORMULIER.id, FORMULIER.id])
    expect(formulieren(ws)[1].antwoorden).toEqual({ scope: { keuze: 'Hogeschool Utrecht' }, sector: { keuze: 'Mbo' }, niveau: { keuzes: ['Niveau 4'] } })
    expect(container.textContent).not.toContain('In het hbo in Utrecht')
    expect([...blok().querySelectorAll('.formulier-overzicht li')].map(li => li.textContent)).toContain('Sector: Mbo')

    await antwoord(ws, 'In het mbo in Utrecht …')
    const { messages } = JSON.parse(localStorage.getItem(STORAGE_CURRENT_CHAT))
    expect(messages.map(m => m.role)).toEqual(['user', 'assistant', 'user', 'assistant'])
    expect(messages.at(-1).content).toBe('In het mbo in Utrecht …')
  })

  it('heeft geen Wijzig meer na een nieuwe vraag of een nieuwe verbinding', async () => {
    let { ws, textarea } = await vraagMetFormulier()
    await bevestig()
    await antwoord(ws, 'In het hbo …')
    expect(knop('Wijzig')).toBeDefined()

    await typ(textarea, 'En in 2020?')
    await act(async () => {
      textarea.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
    })
    expect(knop('Wijzig')).toBeUndefined()
    await act(async () => root.unmount())
    container.remove()
    localStorage.clear()
    FakeWebSocket.reset()

    ;({ ws } = await vraagMetFormulier())
    await bevestig()
    await antwoord(ws, 'In het hbo …')
    await act(async () => { ws.finishClose(1006) })
    expect(knop('Wijzig')).toBeUndefined()
  })

  it('verbergt "Wijzig" van een eerder formulier zodra er een nieuw komt', async () => {
    const { ws } = await vraagMetFormulier()
    await bevestig()
    await act(async () => { ws.emit({ ...FORMULIER, id: 'tweede' }) })
    const blokken = container.querySelectorAll('.formulier')
    expect(blokken).toHaveLength(2)
    expect(blokken[0].querySelector('button')?.textContent).not.toBe('Wijzig')
    expect(blokken[1].querySelector('form')).not.toBeNull()
  })

  it('"Anders formuleren" zet de oorspronkelijke vraag terug, ook na het antwoord', async () => {
    const { ws, textarea } = await vraagMetFormulier()
    await klik(knop(ANDERS_FORMULEREN))
    expect(textarea.value).toBe(VRAAG)
    await typ(textarea, '')

    await bevestig()
    await act(async () => { ws.emit({ ...FORMULIER, id: 'tweede' }) })
    const knoppen = [...container.querySelectorAll('button')].filter(b => naamVan(b) === ANDERS_FORMULEREN)
    expect(knoppen).toHaveLength(2)
    await klik(knoppen[1])
    expect(textarea.value).toBe(VRAAG)
    expect(vragen(ws).filter(m => m.action === 'message')).toHaveLength(1)
  })

  it('laat een fout van de server zien via de gewone foutafhandeling', async () => {
    const { ws } = await vraagMetFormulier()
    await bevestig()
    await act(async () => {
      ws.emit({ type: 'error', message: 'Dit formulier is niet meer open. Stel je vraag opnieuw.', modelafhankelijk: false })
    })
    expect(container.querySelector('.message-bubble-error').textContent).toContain('Dit formulier is niet meer open')
  })

  it('haalt Wijzig weg als de server zegt dat het formulier verlopen is, niet bij een andere fout', async () => {
    const { ws } = await vraagMetFormulier()
    await bevestig()
    await antwoord(ws, 'In het hbo …')
    await act(async () => { ws.emit({ type: 'error', message: 'Iets anders ging mis.', modelafhankelijk: false }) })
    expect(knop('Wijzig')).toBeDefined()

    await act(async () => {
      ws.emit({ type: 'error', message: 'Dit formulier is niet meer open. Stel je vraag opnieuw.', modelafhankelijk: false, formulier_verlopen: true })
    })
    expect(knop('Wijzig')).toBeUndefined()
  })
})

describe('het formulier na herladen (#1306)', () => {
  const vraag = { id: 1, role: 'user', content: VRAAG, done: true, model: 'claude-sonnet' }
  const kaart = { id: 2, role: 'assistant', content: TEKST_VRAGEN, done: true, vast: true, formulier: { id: FORMULIER.id, vragen: FORMULIER.vragen.map(v => ({ meerdere: false, alleen_bij: null, ...v })) } }
  const antwoorden = { scope: { keuze: 'Universiteit Utrecht' }, sector: { keuze: 'Hbo' } }
  const beantwoord = { id: 3, role: 'user', content: 'Instelling of woonplaats: Universiteit Utrecht\nSector: Hbo', done: true, formulierAntwoord: antwoorden, formulierId: FORMULIER.id }

  it('toont een beantwoord formulier ingeklapt met de keuzes, zonder Wijzig', async () => {
    persistCurrentChat('conv-a', [vraag, kaart, beantwoord, { id: 4, role: 'assistant', content: 'Aan de UU …', done: true }])
    await openPage()
    expect([...blok().querySelectorAll('.formulier-overzicht li')].map(li => li.textContent)).toEqual([
      'Instelling of woonplaats: Universiteit Utrecht', 'Sector: Hbo',
    ])
    expect(knop('Wijzig')).toBeUndefined()
    expect(container.querySelectorAll('.message.user')).toHaveLength(1)
  })

  it('toont een onbeantwoord formulier als verlopen, met "Anders formuleren", zonder de keuzebanner', async () => {
    persistCurrentChat('conv-a', [vraag, kaart])
    const { ws, textarea } = await openPage()
    expect(blok().querySelector('form')).toBeNull()
    expect(blok().querySelector('[role="status"]').textContent).toContain('niet meer open')
    expect(container.querySelector('.restored-banner').textContent).toBe('Ingeladen gesprek — stel een nieuwe vraag om door te gaan')

    await klik(knop(ANDERS_FORMULEREN))
    expect(textarea.value).toBe(VRAAG)
    expect(formulieren(ws)).toEqual([])
  })

  it('is dicht zonder keuzes als er een getypte vraag kwam', async () => {
    persistCurrentChat('conv-a', [vraag, kaart, { id: 3, role: 'user', content: 'Laat maar', done: true }])
    await openPage()
    expect(blok().querySelector('form')).toBeNull()
    expect(blok().querySelector('.formulier-overzicht')).toBeNull()
    expect(blok().querySelector('[role="status"]').textContent).toBe('Je stelde een nieuwe vraag; dit formulier is niet ingevuld.')
  })

  it('zet "Antwoord van <model>" onder een formulier van het model, niet onder een uit code', async () => {
    api.fetchSettingsConfig.mockResolvedValueOnce({ models: [{ id: 'claude-sonnet', name: 'Sonnet' }], default_model: 'claude-sonnet' })
    localStorage.setItem(STORAGE_TOKEN, 'tok')
    // eslint-disable-next-line no-unused-vars -- zonder vast
    const { vast, ...vanModel } = kaart
    persistCurrentChat('conv-a', [vraag, vanModel])
    await openPage()
    expect(container.querySelector('.message-model')?.textContent).toBe('Antwoord van Sonnet')
    await act(async () => root.unmount())
    container.remove()

    persistCurrentChat('conv-a', [vraag, kaart])
    await openPage()
    expect(container.querySelector('.message-model')).toBeNull()
  })
})

describe('het oude formaat blijft een kaart (#1306)', () => {
  it('toont vraag + opties als knoppen en stuurt clarification_choice', async () => {
    const { ws } = await vraagMetFormulier({ type: 'clarification', vraag: 'Welk schooljaar?', opties: ['2023/24', 'Alle jaren'] })
    expect(container.querySelector('.formulier')).toBeNull()
    await klik(container.querySelector('button.clarification-btn'))
    expect(vragen(ws).at(-1)).toEqual({ action: 'clarification_choice', choice: '2023/24' })
  })
})
