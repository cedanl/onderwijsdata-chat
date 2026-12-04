// @vitest-environment jsdom
// #1386: "Genereren gestopt", "Antwoord afgebroken" en "Geen antwoord ontvangen" stonden als gewone tekst onder een
// antwoord. Ze zijn nu een statusregel (role="status"), zoals de tijdsgrens en het weggaan al waren. De aankondiging
// gaat via de altijd aanwezige live-regio van de chat (chatSchermlezer.test.js); deze regels zelf zeggen niets
// (aria-live="off"), zodat een schermlezer het niet twee keer voorleest.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'

vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

import { Message } from '../components/Message'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

let root
let container

afterEach(() => {
  act(() => root.unmount())
  container.remove()
})

function render(msg) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  act(() => root.render(createElement(Message, { msg, onSend: vi.fn(), busy: false })))
  return container
}

const statusMet = (el, tekst) => [...el.querySelectorAll('[role="status"]')].find(s => s.textContent.includes(tekst))

describe('statusregels onder een antwoord (#1386)', () => {
  it.each([
    [{ stopped: true }, 'Genereren gestopt'],
    [{ stopped: true, content: '' }, 'Genereren gestopt'],
    [{ truncated: true }, 'Antwoord afgebroken: de maximale lengte is bereikt.'],
    [{ empty: true, content: '' }, 'Geen antwoord ontvangen — stuur je vraag opnieuw'],
  ])('%o staat in een element met role="status"', (extra, tekst) => {
    const el = render({ id: 2, role: 'assistant', content: 'Deel van het antwoord', done: true, ...extra })
    const regel = statusMet(el, tekst)
    expect(regel).toBeDefined()
    expect(regel.classList.contains('message-stopped')).toBe(true)
    expect(regel.getAttribute('aria-live')).toBe('off')
  })

  it('toont "Genereren gestopt" niet bij een stop door de tijdsgrens of door weggaan', () => {
    const el = render({ id: 2, role: 'assistant', content: 'Deel', done: true, stopped: true, timeout: true })
    expect(el.textContent).not.toContain('Genereren gestopt')
  })
})
