// @vitest-environment jsdom
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import ChatInputFooter from '../components/ChatInputFooter'
import Composer from '../components/Composer'
import ChatNavActies from '../components/ChatNavActies'
import { NavSlotContext } from '../navSlot'
import { VERBRUIK_MELDING_ID, verbruikUit } from '../verbruik'
import { metGeavanceerd } from './helpers/geavanceerd'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

// De verbruiksmeter in de voet van het invoerveld (#1463).
const stand = (extra = {}) => verbruikUit({
  periode: 'dag', percentage: 62, vragen_over: 28, reset: 'morgen', dag: 62, maand: 20, melding: null, ...extra,
})

const voet = extra => ({
  connected: true, busy: false, models: [], selectedModel: '', onModelChange: vi.fn(), onStop: vi.fn(),
  onSend: vi.fn(), canSend: true, ...extra,
})

function render(element) {
  const container = document.createElement('div')
  document.body.appendChild(container)
  const root = createRoot(container)
  act(() => root.render(metGeavanceerd(element)))
  return { container, root }
}

// Een vaste klok (#1684): met de echte klok zegt 'Vernieuwt' tussen 00:00 en 01:00 NL "vandaag om 01:00".
// Alleen Date wordt nagebootst, zodat de andere timers van React gewoon lopen.
const MIDDAG_NL = '2026-01-15T11:00:00Z' // 12:00 NL (winter)
const NACHT_NL = '2026-01-15T23:30:00Z' // 00:30 NL op de 16e, voor de UTC-grens
function zetKlok(iso) {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(iso))
}

afterEach(() => {
  document.body.innerHTML = ''
  vi.useRealTimers()
})

describe('UsageMeter in de voet (#1463)', () => {
  it('toont een progressbar met Nederlandse aria-valuetext, links van de tekenteller', () => {
    const { container, root } = render(createElement(ChatInputFooter, voet({ verbruik: stand(), vragenInGesprek: 3, maxVragen: 20 })))
    const balk = container.querySelector('.chat-input-footer [role="progressbar"]')
    expect(balk).not.toBeNull()
    expect(balk.getAttribute('aria-valuenow')).toBe('62')
    expect(balk.getAttribute('aria-valuemin')).toBe('0')
    expect(balk.getAttribute('aria-valuemax')).toBe('100')
    expect(balk.getAttribute('aria-valuetext')).toBe('62 procent van het dagbudget gebruikt, nog ongeveer 28 vragen')
    const kinderen = [...container.querySelector('.chat-input-footer').children].map(c => c.className)
    expect(kinderen.indexOf('usage-meter')).toBe(kinderen.indexOf('message-counter') - 1)
    act(() => root.unmount())
  })

  it('klapt de details open: dag, maand, vragen in dit gesprek en de vernieuwing; Escape sluit ze', () => {
    zetKlok(MIDDAG_NL)
    const { container, root } = render(createElement(ChatInputFooter, voet({ verbruik: stand(), vragenInGesprek: 3, maxVragen: 20 })))
    const knop = container.querySelector('.usage-meter-knop')
    expect(knop.getAttribute('aria-expanded')).toBe('false')
    expect(knop.textContent).toBe('62% verbruikt, details')
    act(() => knop.click())
    expect(knop.getAttribute('aria-expanded')).toBe('true')
    const popover = container.querySelector(`#${knop.getAttribute('aria-controls')}`)
    expect(popover.textContent).toContain('Vandaag62% van het dagbudget')
    expect(popover.textContent).toContain('Deze maand20% van het maandbudget')
    expect(popover.textContent).toContain('Nog ongeveer28 vragen')
    expect(popover.textContent).toContain('Vragen in dit gesprek3/20')
    expect(popover.textContent).toContain('Vernieuwtmorgen om 01:00')
    act(() => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })))
    expect(container.querySelector('.usage-meter-popover')).toBeNull()
    expect(document.activeElement).toBe(knop)
    act(() => root.unmount())
  })

  it('noemt na middernacht de vernieuwing van vandaag om 01:00 (#1684)', () => {
    zetKlok(NACHT_NL)
    const { container, root } = render(createElement(ChatInputFooter, voet({ verbruik: stand(), vragenInGesprek: 3, maxVragen: 20 })))
    const knop = container.querySelector('.usage-meter-knop')
    act(() => knop.click())
    const popover = container.querySelector(`#${knop.getAttribute('aria-controls')}`)
    expect(popover.textContent).toContain('Vernieuwtvandaag om 01:00')
    act(() => root.unmount())
  })

  it('sluit de details bij een klik ernaast', () => {
    const { container, root } = render(createElement(ChatInputFooter, voet({ verbruik: stand() })))
    act(() => container.querySelector('.usage-meter-knop').click())
    expect(container.querySelector('.usage-meter-popover')).not.toBeNull()
    act(() => document.body.dispatchEvent(new Event('pointerdown', { bubbles: true })))
    expect(container.querySelector('.usage-meter-popover')).toBeNull()
    act(() => root.unmount())
  })

  it('toont niets zonder stand (gast, vrijgesteld, 204)', () => {
    const { container, root } = render(createElement(ChatInputFooter, voet()))
    expect(container.querySelector('[role="progressbar"]')).toBeNull()
    expect(container.querySelector('.usage-meter')).toBeNull()
    act(() => root.unmount())
  })

  it('wijst de verstuurknop naar de melding als het budget op is', () => {
    const { container, root } = render(createElement(ChatInputFooter, voet({ canSend: false, budgetOp: true, verbruik: stand({ percentage: 100 }) })))
    const knop = container.querySelector('[aria-label="Verstuur bericht"]')
    expect(knop.getAttribute('aria-disabled')).toBe('true')
    expect(knop.getAttribute('aria-describedby')).toBe(VERBRUIK_MELDING_ID)
    act(() => root.unmount())
  })

  it('zonder budget-op geen aria-describedby op de verstuurknop', () => {
    const { container, root } = render(createElement(ChatInputFooter, voet({ verbruik: stand() })))
    expect(container.querySelector('[aria-label="Verstuur bericht"]').hasAttribute('aria-describedby')).toBe(false)
    act(() => root.unmount())
  })
})

describe('Composer en het budget (#1463)', () => {
  const props = extra => ({
    hasMessages: true, connected: true, busy: false, models: [], selectedModel: '', onModelChange: vi.fn(),
    onStop: vi.fn(), onSubmit: vi.fn(() => true), max: 2000, rejectedDraft: null, clearRejectedDraft: vi.fn(), ...extra,
  })

  it('zet de meter op een telefoon niet in de voet: geen extra regel', () => {
    const { container, root } = render(createElement(Composer, props({ compact: true, verbruik: stand() })))
    expect(container.querySelector('.usage-meter')).toBeNull()
    act(() => root.unmount())
  })

  it('zet de meter op desktop wel in de voet', () => {
    const { container, root } = render(createElement(Composer, props({ verbruik: stand() })))
    expect(container.querySelector('.chat-input-footer .usage-meter [role="progressbar"]')).not.toBeNull()
    act(() => root.unmount())
  })

  it('verstuurt niet als het budget op is en zegt waarom', () => {
    const onSubmit = vi.fn(() => true)
    const { container, root } = render(createElement(Composer, props({ onSubmit, verbruik: stand({ percentage: 100, vragen_over: 0 }) })))
    const veld = container.querySelector('textarea')
    const zet = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set
    act(() => { zet.call(veld, 'Hoeveel studenten?'); veld.dispatchEvent(new Event('input', { bubbles: true })) })
    const knop = container.querySelector('[aria-label="Verstuur bericht"]')
    expect(knop.getAttribute('aria-disabled')).toBe('true')
    expect(knop.getAttribute('aria-describedby')).toBe(VERBRUIK_MELDING_ID)
    act(() => knop.click())
    expect(onSubmit).not.toHaveBeenCalled()
    // #1624: de verstuurmelding stond over de budgetmelding heen. Die staat er al en de knop wijst ernaar: geen tweede.
    expect(container.querySelector('.send-notice').textContent).toBe('')
    expect(container.textContent).not.toContain('Budget op')
    act(() => root.unmount())
  })

  it('zegt ook bij een geweigerd "Opnieuw" niets over de budgetmelding heen (#1624)', () => {
    const { container, root } = render(createElement(Composer, props({ verbruik: stand({ percentage: 100, vragen_over: 0 }), refusal: {}, clearRefusal: vi.fn() })))
    expect(container.querySelector('.send-notice').textContent).toBe('')
    act(() => root.unmount())
  })

  it('zegt wel waarom bij een andere reden, ook als het budget bijna op is', () => {
    const { container, root } = render(createElement(Composer, props({ connected: false, verbruik: stand({ percentage: 90 }) })))
    const veld = container.querySelector('textarea')
    const zet = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set
    act(() => { zet.call(veld, 'Hoeveel studenten?'); veld.dispatchEvent(new Event('input', { bubbles: true })) })
    act(() => container.querySelector('[aria-label="Verstuur bericht"]').click())
    expect(container.querySelector('.send-notice').textContent).toBe('Geen verbinding')
    act(() => root.unmount())
  })
})

describe('het menu-item Verbruik op een telefoon (#1463)', () => {
  function renderMenu(verbruik) {
    const slot = document.createElement('div')
    document.body.appendChild(slot)
    const element = createElement(NavSlotContext.Provider, { value: slot },
      createElement(ChatNavActies, { sidebarOpen: false, onToggleSidebar: vi.fn(), exportMessages: null, verbruik, vragenInGesprek: 4, maxVragen: 20 }))
    const { root } = render(element)
    act(() => slot.querySelector('[aria-label="Meer acties"]').click())
    return { slot, root }
  }

  it('heeft een item Verbruik dat de meter en de details openklapt', () => {
    const { slot, root } = renderMenu(stand({ percentage: 85, dag: 85, vragen_over: 3 }))
    const item = [...slot.querySelectorAll('.navbar-menu-item')].find(b => b.textContent.startsWith('Verbruik'))
    expect(item).toBeDefined()
    expect(item.textContent).toContain('85% van het dagbudget')
    expect(item.getAttribute('aria-expanded')).toBe('false')
    act(() => item.click())
    const details = slot.querySelector(`#${item.getAttribute('aria-controls')}`)
    expect(details.querySelector('[role="progressbar"]').getAttribute('aria-valuenow')).toBe('85')
    expect(details.textContent).toContain('Vragen in dit gesprek4/20')
    act(() => root.unmount())
  })

  it('heeft geen item Verbruik zonder stand', () => {
    const { slot, root } = renderMenu(null)
    expect([...slot.querySelectorAll('.navbar-menu-item')].some(b => b.textContent.startsWith('Verbruik'))).toBe(false)
    act(() => root.unmount())
  })
})
