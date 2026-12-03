// @vitest-environment jsdom
import { describe, it, expect, afterEach, vi } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import ChatInputFooter from '../components/ChatInputFooter'
import { MESSAGE_COUNTER_ID } from '../components/MessageCounter'
import { MAX_MESSAGE_CHARS } from '../constants'
import { metGeavanceerd } from './helpers/geavanceerd'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const models = [{ id: 'openai/gpt-oss-120b', name: 'GPT-OSS' }]

function renderFooter(props) {
  const container = document.createElement('div')
  document.body.appendChild(container)
  const root = createRoot(container)
  act(() => root.render(metGeavanceerd(createElement(ChatInputFooter, props))))
  return { container, root }
}

function focusableOrder(container) {
  return [...container.querySelectorAll('.chat-input-footer button, .chat-input-footer select')]
    .map(el => el.getAttribute('aria-label') || el.title || '')
}

function childOrder(container) {
  return [...container.querySelector('.chat-input-footer').children]
    .map(c => c.className || c.title)
}

afterEach(() => {
  document.body.innerHTML = ''
})

describe('ChatInputFooter tab-volgorde', () => {
  it('plaatst de verzendknop in DOM-volgorde vóór de modelpicker', () => {
    const { container, root } = renderFooter({
      connected: true,
      busy: false,
      models,
      selectedModel: 'openai/gpt-oss-120b',
      onModelChange: vi.fn(),
      onStop: vi.fn(),
      onSend: vi.fn(),
      canSend: true,
    })
    expect(focusableOrder(container)).toEqual(['Verstuur bericht', 'Model'])
    act(() => root.unmount())
  })

  it('toont eerst de verbindingsstatus, dan verzenden, dan de modelpicker', () => {
    const { container, root } = renderFooter({
      connected: false,
      busy: false,
      models,
      selectedModel: 'openai/gpt-oss-120b',
      onModelChange: vi.fn(),
      onStop: vi.fn(),
      onSend: vi.fn(),
      canSend: true,
    })
    // The counter's live region (#481) is always mounted, empty below 80%; it is not focusable.
    expect(childOrder(container)).toEqual(['ws-reconnecting', 'message-counter', 'send-btn', 'model-picker'])
    act(() => root.unmount())
  })

  it('houdt de stopknop in DOM-volgorde vóór de modelpicker', () => {
    const { container, root } = renderFooter({
      connected: true,
      busy: true,
      models,
      selectedModel: 'openai/gpt-oss-120b',
      onModelChange: vi.fn(),
      onStop: vi.fn(),
      onSend: vi.fn(),
      canSend: true,
    })
    expect(focusableOrder(container)).toEqual(['Stop genereren', 'Model'])
    act(() => root.unmount())
  })
})

describe('ChatInputFooter verbindingsstatus (#532)', () => {
  const props = connected => ({
    connected,
    busy: false,
    models,
    selectedModel: 'openai/gpt-oss-120b',
    onModelChange: vi.fn(),
    onStop: vi.fn(),
    onSend: vi.fn(),
    canSend: true,
  })
  const status = container => container.querySelector('.chat-input-footer [role="status"][aria-live="polite"]')
  const setOnline = value => Object.defineProperty(navigator, 'onLine', { configurable: true, value })
  const fire = type => act(() => { window.dispatchEvent(new Event(type)) })

  afterEach(() => {
    delete navigator.onLine
  })

  it('houdt de live region leeg gemount zolang de verbinding er is', () => {
    setOnline(true)
    const { container, root } = renderFooter(props(true))
    const el = status(container)
    expect(el).not.toBeNull()
    expect(el.textContent).toBe('')
    expect(el.querySelector('.ws-dot')).toBeNull()
    act(() => root.unmount())
  })

  it('meldt offline en weer online in hetzelfde element', () => {
    setOnline(true)
    const { container, root } = renderFooter(props(true))
    const el = status(container)

    setOnline(false)
    fire('offline')
    expect(status(container)).toBe(el)
    expect(el.textContent).toBe('Je bent offline. Verbinding herstelt zodra je weer online bent.')
    expect(el.querySelector('.ws-dot')).not.toBeNull()

    setOnline(true)
    fire('online')
    expect(status(container)).toBe(el)
    expect(el.textContent).toBe('')
    act(() => root.unmount())
  })

  it('toont het herstel van de verbinding in hetzelfde element', () => {
    setOnline(true)
    const { container, root } = renderFooter(props(true))
    const el = status(container)

    act(() => root.render(metGeavanceerd(createElement(ChatInputFooter, props(false)))))

    expect(status(container)).toBe(el)
    expect(el.textContent).toBe('Verbinding herstellen...')
    act(() => root.unmount())
  })

  it('blijft zichtbaar terwijl een vraag loopt', () => {
    setOnline(false)
    const { container, root } = renderFooter({ ...props(false), busy: true })
    expect(status(container).textContent).toBe('Je bent offline. Verbinding herstelt zodra je weer online bent.')
    act(() => root.unmount())
  })
})

describe('ChatInputFooter tekenteller (#481)', () => {
  const props = text => ({
    connected: true,
    busy: false,
    models,
    selectedModel: 'openai/gpt-oss-120b',
    onModelChange: vi.fn(),
    onStop: vi.fn(),
    onSend: vi.fn(),
    canSend: true,
    text,
  })
  const counter = container => container.querySelector('.message-counter')

  it('blijft leeg onder 80% van het maximum, maar de live region staat al klaar', () => {
    const { container, root } = renderFooter(props('x'.repeat(Math.ceil(MAX_MESSAGE_CHARS * 0.8) - 1)))
    const el = counter(container)
    expect(el.textContent).toBe('')
    expect(el.getAttribute('role')).toBe('status')
    expect(el.getAttribute('aria-live')).toBe('polite')
    expect(el.id).toBe(MESSAGE_COUNTER_ID)
    act(() => root.unmount())
  })

  it('toont vanaf 80% "n / max", beleefd aangekondigd', () => {
    const n = Math.ceil(MAX_MESSAGE_CHARS * 0.8)
    const { container, root } = renderFooter(props('x'.repeat(n)))
    const el = counter(container)
    expect(el.textContent).toContain(`${n} / ${MAX_MESSAGE_CHARS}`)
    expect(el.getAttribute('role')).toBe('status')
    expect(el.getAttribute('aria-live')).toBe('polite')
    expect(el.classList.contains('message-counter--limit')).toBe(false)
    act(() => root.unmount())
  })

  it('krijgt de waarschuwingsstijl op de grens', () => {
    const { container, root } = renderFooter(props('x'.repeat(MAX_MESSAGE_CHARS)))
    const el = counter(container)
    expect(el.classList.contains('message-counter--limit')).toBe(true)
    expect(el.classList.contains('message-counter--over')).toBe(false)
    act(() => root.unmount())
  })

  it('toont een te lange tekst als te lang', () => {
    const { container, root } = renderFooter(props('x'.repeat(MAX_MESSAGE_CHARS + 5)))
    const el = counter(container)
    expect(el.classList.contains('message-counter--over')).toBe(true)
    expect(el.textContent).toContain(`${MAX_MESSAGE_CHARS + 5} / ${MAX_MESSAGE_CHARS}`)
    expect(el.textContent).toMatch(/te lang/i)
    act(() => root.unmount())
  })

  it('telt tegen het maximum dat het meekrijgt (#501)', () => {
    const { container, root } = renderFooter({ ...props('x'.repeat(51)), max: 50 })
    const el = counter(container)
    expect(el.textContent).toContain('51 / 50')
    expect(el.classList.contains('message-counter--over')).toBe(true)
    act(() => root.unmount())
  })

  it('houdt de verzendknop vóór de modelpicker in de tab-volgorde', () => {
    const { container, root } = renderFooter(props('x'.repeat(MAX_MESSAGE_CHARS)))
    expect(focusableOrder(container)).toEqual(['Verstuur bericht', 'Model'])
    act(() => root.unmount())
  })
})

// #612: op een telefoon schoof het invoerkader 46 px omhoog zodra de teller verscheen (vanaf 80%), en nog eens bij
// "te lang". De teller blijft nu in de rij van het veld; jsdom rekent geen layout, dus de CSS ligt hier vast en
// tests/e2e/mobiel-tikvlakken.spec.js meet het in de browser.
describe('ChatInputFooter zonder sprong (#612)', () => {
  const css = readFileSync(join(__dirname, '..', 'styles.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
  const regels = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, kiezer, body]) => ({ kiezer: kiezer.trim(), body }))
  const props = text => ({
    connected: true, busy: false, models, selectedModel: 'openai/gpt-oss-120b', onModelChange: vi.fn(),
    onStop: vi.fn(), onSend: vi.fn(), canSend: true, text,
  })

  it('geeft de voet geen eigen regel omdat de teller tekst heeft', () => {
    const opTeller = regels.filter(r => r.kiezer.includes('.message-counter'))
    expect(opTeller.length).toBeGreaterThan(0)
    for (const { kiezer, body } of opTeller) {
      expect(body, kiezer).not.toMatch(/(?:^|[;\s])flex(?:-basis)?:[^;]*100%/)
      expect(body, kiezer).not.toMatch(/flex-wrap:\s*wrap/)
    }
  })

  // #649: de eigen regel voor de verbindingsmelding liet de pil bij het verbinden 44 px zakken; de melding staat nu
  // boven de pil (composerStabiel.test.js).
  it('geeft de voet ook voor de verbindingsmelding geen eigen regel', () => {
    const opWs = regels.filter(r => r.kiezer.includes('.chat-input-footer:has(.ws-reconnecting'))
    expect(opWs).toEqual([])
  })

  it('verbergt het advies op een smal scherm alleen visueel, zoals .sr-only', () => {
    const blok = css.match(/@media \(max-width: 600px\)\s*{[^{}]*\.message-counter-advies\s*{([^}]*)}/)?.[1]
    expect(blok).toBeDefined()
    for (const decl of [/position:\s*absolute/, /width:\s*1px/, /height:\s*1px/, /clip-path:\s*inset\(50%\)/]) {
      expect(blok).toMatch(decl)
    }
    expect(blok).not.toMatch(/display:\s*none|visibility:\s*hidden/)
  })

  it('zet het advies in een eigen element, de zin zelf blijft gelijk', () => {
    const { container, root } = renderFooter(props('x'.repeat(MAX_MESSAGE_CHARS + 1)))
    const el = container.querySelector('.message-counter')
    expect(el.textContent).toContain(' · te lang, kort je bericht in')
    expect(el.querySelector('.message-counter-advies').textContent).toBe(', kort je bericht in')
    act(() => root.unmount())
  })

  it('heeft geen advies zolang de tekst niet te lang is', () => {
    const { container, root } = renderFooter(props('x'.repeat(MAX_MESSAGE_CHARS)))
    expect(container.querySelector('.message-counter-advies')).toBeNull()
    act(() => root.unmount())
  })
})

// #1370: the model picker, with its provider caption, sits under the input field only with "Geavanceerd" on; the
// privacy text therefore names the "Antwoord van ..." line under each answer instead.
describe('ChatInputFooter modelkeuze en Geavanceerd (#1370)', () => {
  const metProvider = [{ id: 'azure_ai/claude', name: 'Claude', provider: 'Microsoft Azure AI Foundry' }]
  const props = {
    connected: true,
    busy: false,
    models: metProvider,
    selectedModel: 'azure_ai/claude',
    onModelChange: vi.fn(),
    onStop: vi.fn(),
    onSend: vi.fn(),
    canSend: true,
  }

  function renderMet(aan) {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    act(() => root.render(metGeavanceerd(createElement(ChatInputFooter, props), aan)))
    return { container, root }
  }

  it('toont zonder Geavanceerd geen modelkeuze en geen dienst', () => {
    const { container, root } = renderMet(false)
    expect(container.querySelector('.model-picker')).toBeNull()
    expect(container.querySelector('select[aria-label="Model"]')).toBeNull()
    expect(container.textContent).not.toContain('Via ')
    act(() => root.unmount())
  })

  it('toont met Geavanceerd de modelkeuze met "Via <provider>"', () => {
    const { container, root } = renderMet(true)
    expect(container.querySelector('select[aria-label="Model"]')).not.toBeNull()
    expect(container.querySelector('.model-picker-provider').textContent).toBe('Via Microsoft Azure AI Foundry')
    act(() => root.unmount())
  })
})
