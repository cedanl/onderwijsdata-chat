// @vitest-environment jsdom
import { describe, it, expect, afterEach } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import VerbruikMelding from '../components/VerbruikMelding'
import { VERBRUIK_MELDING_ID, verbruikUit } from '../verbruik'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

// De melding over het tokenbudget boven het invoerveld (#1463).
const MELDING_DAG = 'Je hebt het budget voor vandaag bereikt. Morgen om 01:00 kun je weer vragen stellen; je gesprekken en rapporten blijven gewoon staan.'
const stand = (percentage, vragenOver, extra = {}) => verbruikUit({
  periode: 'dag', percentage, vragen_over: vragenOver, reset: 'morgen', dag: percentage, maand: 10, melding: null, ...extra,
})

let root
let container
function toon(verbruik) {
  act(() => root.render(createElement(VerbruikMelding, { verbruik })))
}
const live = () => container.querySelector('[aria-live="polite"]')
const banner = () => container.querySelector(`#${VERBRUIK_MELDING_ID}`)

function mount() {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
}

afterEach(() => {
  act(() => root.unmount())
  document.body.innerHTML = ''
})

describe('VerbruikMelding (#1463)', () => {
  it('toont onder 80% en zonder stand niets, maar de live region staat klaar', () => {
    mount()
    toon(null)
    expect(banner()).toBeNull()
    expect(live().textContent).toBe('')
    toon(stand(62, 28))
    expect(banner()).toBeNull()
    expect(live().textContent).toBe('')
  })

  it('waarschuwt vanaf 80% in amber met icoon en tekst, en kondigt dat één keer aan', () => {
    mount()
    toon(stand(10, 70))
    toon(stand(82, 13))
    expect(banner().classList.contains('context-limit-banner--warn')).toBe(true)
    expect(banner().querySelector('svg[aria-hidden="true"]')).not.toBeNull()
    expect(banner().textContent).toBe('Bijna op: nog ongeveer 13 vragen vandaag. Zware vragen kosten meer.')
    expect(banner().hasAttribute('aria-live')).toBe(false)
    expect(live().textContent).toBe('Bijna op: nog ongeveer 13 vragen vandaag. Zware vragen kosten meer.')

    // Een nieuwe stand boven 80, onder 95: de banner volgt, de aankondiging niet.
    toon(stand(88, 8))
    expect(banner().textContent).toContain('nog ongeveer 8 vragen')
    expect(live().textContent).toBe('Bijna op: nog ongeveer 13 vragen vandaag. Zware vragen kosten meer.')
  })

  it('kondigt 95% opnieuw aan', () => {
    mount()
    toon(stand(82, 13))
    toon(stand(96, 2))
    expect(banner().classList.contains('context-limit-banner--warn')).toBe(true)
    expect(live().textContent).toBe('Bijna op: nog ongeveer 2 vragen vandaag. Zware vragen kosten meer.')
  })

  it('toont op 100% de rode banner met de melding van de server', () => {
    mount()
    toon(stand(97, 1))
    toon(stand(100, 0, { melding: MELDING_DAG }))
    expect(banner().classList.contains('context-limit-banner--full')).toBe(true)
    expect(banner().textContent).toBe(MELDING_DAG)
    expect(live().textContent).toBe(MELDING_DAG)
  })

  it('begint opnieuw na een nieuwe dag', () => {
    mount()
    toon(stand(100, 0, { melding: MELDING_DAG }))
    toon(stand(0, 75))
    expect(banner()).toBeNull()
    expect(live().textContent).toBe('')
    toon(stand(81, 14))
    expect(live().textContent).toContain('nog ongeveer 14 vragen')
  })
})
