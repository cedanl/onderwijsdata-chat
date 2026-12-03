// @vitest-environment jsdom
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import InstellingPicker from '../components/InstellingPicker'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const INSTELLINGEN = [
  { naam: 'Hogeschool Utrecht', type: 'hbo', aliassen: ['HU'] },
  { naam: 'Universiteit Utrecht', type: 'wo', aliassen: ['UU'] },
  { naam: 'Universiteit Leiden', type: 'wo', aliassen: [] },
]

let root
let container

async function render(props = {}) {
  vi.stubGlobal('fetch', vi.fn())
  // jsdom kent geen scrollIntoView; de kiezer scrolt de gemarkeerde optie in beeld.
  Element.prototype.scrollIntoView = () => {}
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => {
    root.render(createElement(InstellingPicker, { inputId: 'inst', value: '', onChange: vi.fn(), instellingen: INSTELLINGEN, ...props }))
  })
}

const input = () => container.querySelector('input')
const options = () => [...container.querySelectorAll('[role="option"]')]
const emptyState = () => container.querySelector('.instelling-empty')
const niveauButton = (label) => [...container.querySelectorAll('button')].find(b => b.textContent.startsWith(label))
const listbox = () => container.querySelector('[role="listbox"]')
const naam = o => o.querySelector('span').textContent
const press = key => act(async () => {
  input().dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }))
})

async function type(text) {
  await act(async () => {
    input().focus()
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set
    setter.call(input(), text)
    input().dispatchEvent(new Event('input', { bubbles: true }))
  })
}

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  vi.unstubAllGlobals()
  delete Element.prototype.scrollIntoView
})

describe('InstellingPicker empty state', () => {
  it('explains a search without a match inside the level filter and offers to clear it', async () => {
    await render()
    await act(async () => { niveauButton('WO').click() })
    await type('Hogeschool Utrecht')
    expect(options()).toHaveLength(0)
    expect(emptyState().textContent).toContain('Geen instellingen gevonden voor ‘Hogeschool Utrecht’ binnen WO')

    await act(async () => { emptyState().querySelector('button').click() })
    expect(emptyState()).toBeNull()
    expect(options().map(o => o.textContent)).toEqual(['Hogeschool Utrechthbo'])
  })

  it('shows no filter action when no level filter is set', async () => {
    await render()
    await type('Sorbonne')
    expect(emptyState().textContent).toContain('Geen instellingen gevonden voor ‘Sorbonne’')
    expect(emptyState().querySelector('button')).toBeNull()
  })
})

describe('InstellingPicker suggesties (#496 F04)', () => {
  it('biedt bij een typefout de dichtstbijzijnde naam aan en kiest die met een klik', async () => {
    const onChange = vi.fn()
    await render({ onChange })
    await type('Hogescool Utrecht')
    expect(options()).toHaveLength(0)
    expect(emptyState().textContent).toContain('Bedoel je Hogeschool Utrecht?')

    await act(async () => { emptyState().querySelector('.instelling-suggesties button').click() })
    expect(onChange).toHaveBeenLastCalledWith('Hogeschool Utrecht')
    expect(emptyState()).toBeNull()
  })

  it('houdt een enkel woord tegen elk woord van de naam', async () => {
    await render()
    await type('Univerciteit')
    expect(emptyState().textContent).toMatch(/Bedoel je .*Universiteit (Leiden|Utrecht)/)
  })

  it('noemt hoogstens drie namen', async () => {
    await render()
    await type('Univerciteit')
    expect(emptyState().querySelectorAll('.instelling-suggesties button').length).toBeLessThanOrEqual(3)
  })

  it('zegt niets als niets in de buurt komt', async () => {
    await render()
    await type('Sorbonne')
    expect(emptyState().textContent).not.toContain('Bedoel je')
  })
})

describe('InstellingPicker closing', () => {
  it('closes the list when the input loses focus to the rest of the form', async () => {
    await render()
    await type('Utrecht')
    expect(options()).toHaveLength(2)
    await act(async () => { input().blur() })
    expect(options()).toHaveLength(0)
  })

  it('closes the list on selection', async () => {
    const onChange = vi.fn()
    await render({ onChange })
    await type('Leiden')
    await act(async () => { options()[0].dispatchEvent(new MouseEvent('mousedown', { bubbles: true })) })
    expect(onChange).toHaveBeenLastCalledWith('Universiteit Leiden')
    expect(options()).toHaveLength(0)
  })
})

describe('InstellingPicker lijst (#836)', () => {
  it('haalt /api/instellingen niet zelf op: de lijst komt van App', async () => {
    await render()
    await type('Utrecht')
    expect(options().map(o => o.textContent)).toEqual(expect.arrayContaining([expect.stringContaining('Hogeschool Utrecht')]))
    expect(fetch).not.toHaveBeenCalled()
  })
})

describe('InstellingPicker als combobox (#1358)', () => {
  it('zegt dat het veld een combobox is, met de lijst die het bestuurt en of die open is', async () => {
    await render()
    expect(input().getAttribute('role')).toBe('combobox')
    expect(input().getAttribute('aria-autocomplete')).toBe('list')
    expect(input().getAttribute('aria-expanded')).toBe('false')

    await type('Utrecht')
    expect(input().getAttribute('aria-expanded')).toBe('true')
    expect(input().getAttribute('aria-controls')).toBe(listbox().id)
    expect(listbox().id).not.toBe('')

    await press('Escape')
    expect(listbox()).toBeNull()
    expect(input().getAttribute('aria-expanded')).toBe('false')
  })

  it('geeft de lijst een naam', async () => {
    await render()
    await type('Utrecht')
    expect(container.querySelector('[role="listbox"][aria-label="Onderwijsinstellingen"]')).toBe(listbox())
  })

  it('wijst met aria-activedescendant de gemarkeerde optie aan, elk met een eigen id', async () => {
    await render()
    await type('Utrecht')
    const ids = options().map(o => o.id)
    expect(ids.every(Boolean)).toBe(true)
    expect(new Set(ids).size).toBe(ids.length)
    expect(input().hasAttribute('aria-activedescendant')).toBe(false)

    await press('ArrowDown')
    expect(input().getAttribute('aria-activedescendant')).toBe(options()[0].id)
    await press('ArrowDown')
    expect(input().getAttribute('aria-activedescendant')).toBe(options()[1].id)

    await press('Escape')
    expect(input().hasAttribute('aria-activedescendant')).toBe(false)
  })

  it('kiest een optie met alleen een click, zoals een schermlezer die stuurt', async () => {
    const onChange = vi.fn()
    await render({ onChange })
    await type('Leiden')
    await act(async () => { options()[0].dispatchEvent(new MouseEvent('click', { bubbles: true })) })
    expect(onChange).toHaveBeenLastCalledWith('Universiteit Leiden')
    expect(listbox()).toBeNull()
  })

  it('houdt de focus in het veld bij een muisklik op een optie', async () => {
    await render()
    await type('Leiden')
    const neer = new MouseEvent('mousedown', { bubbles: true, cancelable: true })
    await act(async () => { options()[0].dispatchEvent(neer) })
    expect(neer.defaultPrevented).toBe(true)
  })
})

describe('InstellingPicker rangorde (#1360)', () => {
  it('zet een exacte naam boven een langere naam die hem bevat', async () => {
    await render({ instellingen: [
      { naam: 'Theologische Universiteit Utrecht', type: 'wo', aliassen: [] },
      { naam: 'Universiteit Utrecht', type: 'wo', aliassen: ['UU'] },
    ] })
    await type('universiteit utrecht')
    expect(naam(options()[0])).toBe('Universiteit Utrecht')
  })

  it('zet een exacte afkorting bovenaan', async () => {
    await render({ instellingen: [
      { naam: 'Hanzehogeschool Groningen', type: 'hbo', aliassen: [] },
      { naam: 'Hogeschool van Arnhem en Nijmegen', type: 'hbo', aliassen: ['HAN'] },
    ] })
    await type('HAN')
    expect(naam(options()[0])).toBe('Hogeschool van Arnhem en Nijmegen')
  })

  it('vergelijkt de afkorting zonder op hoofdletters te letten', async () => {
    await render({ instellingen: [
      { naam: 'Christelijke Hogeschool Ede', type: 'hbo', aliassen: [] },
      { naam: 'Hogeschool Rotterdam', type: 'hbo', aliassen: ['HR'] },
    ] })
    await type('hr')
    expect(naam(options()[0])).toBe('Hogeschool Rotterdam')
  })

  it('kiest met ArrowDown en Enter de exacte treffer', async () => {
    const onChange = vi.fn()
    await render({ onChange, instellingen: [
      { naam: 'Theologische Universiteit Utrecht', type: 'wo', aliassen: [] },
      { naam: 'Universiteit Utrecht', type: 'wo', aliassen: ['UU'] },
    ] })
    await type('Universiteit Utrecht')
    await press('ArrowDown')
    await press('Enter')
    expect(onChange).toHaveBeenLastCalledWith('Universiteit Utrecht')
  })

  it('zet namen die met de term beginnen voor namen die hem later bevatten, en houdt verder de lijstvolgorde', async () => {
    await render({ instellingen: [
      { naam: 'Christelijke Hogeschool Ede', type: 'hbo', aliassen: [] },
      { naam: 'Hogeschool Utrecht', type: 'hbo', aliassen: ['HU'] },
      { naam: 'Hanzehogeschool Groningen', type: 'hbo', aliassen: [] },
      { naam: 'Hogeschool Rotterdam', type: 'hbo', aliassen: ['HR'] },
      { naam: 'Universiteit Leiden', type: 'wo', aliassen: [] },
    ] })
    await type('hoge')
    expect(options().map(naam)).toEqual([
      'Hogeschool Utrecht',
      'Hogeschool Rotterdam',
      'Christelijke Hogeschool Ede',
      'Hanzehogeschool Groningen',
    ])
  })
})
