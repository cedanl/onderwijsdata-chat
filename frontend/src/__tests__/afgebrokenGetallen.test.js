// @vitest-environment jsdom
// #1385: een antwoord dat afbrak voor message_end, kreeg de getalcontrole nooit. Zijn getallen bleven "…" met de naam
// "getal wordt gecontroleerd" en aria-busy, voor altijd, zonder uitleg. Nu heten ze "getal niet gecontroleerd", wachten
// ze niet meer (geen aria-busy), en zegt de melding onder het bericht waarom, in dezelfde role="status".
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import REGEL from './fixtures/getalregel.json'
import { Message } from '../components/Message'
import WachtTekst from '../components/WachtTekst'
import { AFGEBROKEN_GETALLEN, NIET_GECONTROLEERD_LABEL, WACHT_LABEL } from '../getalWacht'

vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

globalThis.IS_REACT_ACT_ENVIRONMENT = true
window.matchMedia ??= q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

let root
let container

afterEach(async () => {
  if (root) await act(async () => root.unmount())
  container?.remove()
  root = null
})

async function render(element) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(element) })
}

const TEKST = 'Er zijn **27.135** studenten, van wie 70,6% slaagt.'
const afgebroken = (extra = {}) => ({
  id: 2, role: 'assistant', content: TEKST, done: true, interrupted: true, getalregel: REGEL, ...extra,
})
const bericht = (msg, props = {}) => createElement(Message, { msg, busy: false, onSend() {}, onClarification() {}, herhaal: () => {}, ...props })
const plekken = () => [...container.querySelectorAll('.getal-wacht')]

describe('de getallen van een afgebroken antwoord (rehypeGetalWacht en WachtTekst)', () => {
  it('in markdown: "…" zonder aria-busy, met een naam zonder "wordt gecontroleerd"', async () => {
    await render(bericht(afgebroken()))
    expect(plekken()).toHaveLength(2)
    for (const plek of plekken()) {
      expect(plek.textContent).toBe('…')
      expect(plek.getAttribute('role')).toBe('img')
      expect(plek.hasAttribute('aria-busy')).toBe(false)
      expect(plek.getAttribute('aria-label')).toBe(NIET_GECONTROLEERD_LABEL)
      expect(plek.getAttribute('aria-label')).not.toContain('wordt gecontroleerd')
    }
    expect(container.textContent).not.toContain('27.135')
  })

  it('in de tussentekst (WachtTekst): dezelfde naam, geen aria-busy', async () => {
    await render(bericht(afgebroken({ tussentekst: ['Ik vond 12.345 rijen.'], tools: [{ name: 'get_cbs', done: true }] })))
    await act(async () => { container.querySelector('.reasoning-toggle').click() })
    const tussen = container.querySelector('.reasoning-tussentekst .getal-wacht')
    expect(tussen).not.toBeNull()
    expect(tussen.getAttribute('aria-label')).toBe(NIET_GECONTROLEERD_LABEL)
    expect(tussen.hasAttribute('aria-busy')).toBe(false)
  })

  it('WachtTekst los: afgebroken zonder aria-busy, tijdens het streamen zoals het was', async () => {
    await render(createElement('div', null,
      createElement('p', { id: 'a' }, createElement(WachtTekst, { tekst: 'Er zijn 27.135 studenten.', regel: REGEL, afgebroken: true })),
      createElement('p', { id: 's' }, createElement(WachtTekst, { tekst: 'Er zijn 27.135 studenten.', regel: REGEL }))))
    const a = container.querySelector('#a .getal-wacht')
    const s = container.querySelector('#s .getal-wacht')
    expect(a.getAttribute('aria-label')).toBe(NIET_GECONTROLEERD_LABEL)
    expect(a.hasAttribute('aria-busy')).toBe(false)
    expect(s.getAttribute('aria-label')).toBe(WACHT_LABEL)
    expect(s.getAttribute('aria-busy')).toBe('true')
  })

  it('tijdens het streamen (niet afgebroken) blijven naam en aria-busy zoals ze waren', async () => {
    await render(bericht({ id: 2, role: 'assistant', content: TEKST, done: false, getalregel: REGEL }))
    expect(plekken().length).toBeGreaterThan(0)
    for (const plek of plekken()) {
      expect(plek.getAttribute('aria-label')).toBe(WACHT_LABEL)
      expect(plek.getAttribute('aria-busy')).toBe('true')
    }
    expect(container.textContent).not.toContain(AFGEBROKEN_GETALLEN)
  })
})

describe('de melding onder een afgebroken antwoord met getallen', () => {
  it('zegt waarom de getallen er niet staan, vóór "Probeer opnieuw", in één role="status"', async () => {
    await render(bericht(afgebroken()))
    const meldingen = [...container.querySelectorAll('.message-stopped')]
    expect(meldingen).toHaveLength(1)
    const [melding] = meldingen
    expect(melding.getAttribute('role')).toBe('status')
    expect(melding.getAttribute('aria-live')).toBe('polite')
    expect(melding.textContent).toBe(`Verbinding verbroken — antwoord onvolledig ${AFGEBROKEN_GETALLEN} Probeer opnieuw`)
    // Geen tweede live-regio voor de zin: alleen de melding zelf is er een in het bericht.
    expect(melding.querySelectorAll('[role="status"], [aria-live]')).toHaveLength(0)
    const zin = melding.querySelector('.message-niet-gecontroleerd')
    const knop = melding.querySelector('button.message-continue')
    expect(knop.textContent).toBe('Probeer opnieuw')
    expect(zin.compareDocumentPosition(knop) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('ook als de verbinding terug is', async () => {
    await render(bericht(afgebroken(), { verbinding: true }))
    expect(container.querySelector('.message-stopped').textContent)
      .toBe(`Antwoord afgebroken — de verbinding is terug ${AFGEBROKEN_GETALLEN} Probeer opnieuw`)
  })

  it('zonder getallen die wachten geen zin: er is niets weggelaten', async () => {
    await render(bericht(afgebroken({ content: 'In 2024 waren het er 812.' })))
    expect(container.querySelector('.message-stopped').textContent).toBe('Verbinding verbroken — antwoord onvolledig Probeer opnieuw')
  })

  it('de kopieerknop kopieert wat in beeld staat: de getallen als "…"', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    await render(bericht(afgebroken()))
    await act(async () => { container.querySelector('.copy-btn-message').click() })
    expect(writeText.mock.calls.at(-1)[0]).toBe('Er zijn **…** studenten, van wie … slaagt.')
  })
})
