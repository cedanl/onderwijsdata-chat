// @vitest-environment jsdom
// #1306: het verduidelijkingsformulier zoals een schermlezer en een toetsenbordgebruiker het tegenkomen. Per vraag een
// fieldset met de vraag als legend, native radioknoppen (vinkjes bij `meerdere`), "Anders" met een benoemd tekstveld,
// één submitknop als laatste tabstop. Geen "Anders formuleren" onder het formulier, in geen enkele stand (#1312). Axe
// vindt er niets op.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import axe from 'axe-core'
import VerduidelijkingsFormulier from '../components/VerduidelijkingsFormulier'
import { formulierUit } from '../formulierState'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const FORMULIER = formulierUit({
  id: 'f1',
  vragen: [
    {
      sleutel: 'scope', kop: 'Instelling of woonplaats', vraag: "Over welke 'Utrecht' gaat je vraag?",
      opties: [{ label: 'Hogeschool Utrecht', aanbevolen: true }, { label: 'Universiteit Utrecht', beschrijving: 'de wo-instelling' }],
    },
    {
      sleutel: 'niveau', kop: 'Niveau', vraag: 'Welke opleidingsniveaus?', meerdere: true,
      opties: [{ label: 'Bachelor', aanbevolen: true }, { label: 'Master' }],
    },
  ],
})
// #1312: ook een aanroeper die de oude prop nog meegeeft, krijgt geen knop.
const OUDE_PROP = { onAndersFormuleren: vi.fn() }
const geenAndersFormuleren = blok => {
  expect(blok.textContent).not.toMatch(/Anders formuleren/)
  expect(blok.querySelector('.clarification-reformulate')).toBeNull()
}

let root
let container

async function render(props) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  const formulier = createElement(VerduidelijkingsFormulier, { formulier: FORMULIER, ...props })
  await act(async () => { root.render(createElement('main', null, createElement('h1', null, 'Chat'), formulier)) })
  return container.querySelector('.formulier')
}

afterEach(async () => {
  if (root) await act(async () => root.unmount())
  container?.remove()
  root = null
})

// De toegankelijke naam van een invoer: de tekst van zijn <label>, of aria-label.
const naamVan = el => (el.getAttribute('aria-label') ?? el.closest('label')?.textContent ?? '').replace(/\s+/g, ' ').trim()
const FOCUSABLE = 'a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])'
// Wat Tab bereikt: van een radiogroep alleen de gekozen knop (native gedrag), uitgeschakelde elementen niet.
function tabVolgorde(scope) {
  return [...scope.querySelectorAll(FOCUSABLE)].filter(el => {
    if (el.disabled) return false
    if (el.type !== 'radio') return true
    const groep = [...scope.querySelectorAll(`input[type="radio"][name="${el.name}"]`)]
    return groep.some(r => r.checked) ? el.checked : groep[0] === el
  })
}

async function verander(el, waarde) {
  const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set
  await act(async () => {
    set.call(el, waarde)
    el.dispatchEvent(new Event('input', { bubbles: true }))
  })
}

describe('VerduidelijkingsFormulier', () => {
  it('heeft per vraag een fieldset met de vraag als legend; meerdere staat erbij', async () => {
    const blok = await render({ status: 'open', onVerstuur: vi.fn(() => true) })
    const sets = [...blok.querySelectorAll('fieldset')]
    expect(sets.map(f => f.querySelector('legend').textContent)).toEqual([
      "Over welke 'Utrecht' gaat je vraag?",
      'Welke opleidingsniveaus? (meer keuzes mogelijk)',
    ])
    expect([...sets[0].querySelectorAll('input')].map(i => i.type)).toEqual(['radio', 'radio', 'radio'])
    expect([...sets[1].querySelectorAll('input')].map(i => i.type)).toEqual(['checkbox', 'checkbox', 'checkbox'])
    expect([...sets[0].querySelectorAll('input')].map(naamVan)).toEqual([
      'Hogeschool Utrecht', 'Universiteit Utrecht — de wo-instelling', 'Anders',
    ])
    // Eén radiogroep per vraag.
    expect(new Set([...sets[0].querySelectorAll('input')].map(i => i.name)).size).toBe(1)
  })

  it('heeft de aanbevolen optie vooraf gekozen en krijgt de focus als het open binnenkomt', async () => {
    const blok = await render({ status: 'open', onVerstuur: vi.fn(() => true) })
    const gekozen = [...blok.querySelectorAll('input:checked')].map(naamVan)
    expect(gekozen).toEqual(['Hogeschool Utrecht', 'Bachelor'])
    expect(document.activeElement).toBe(blok)
    expect(blok.querySelector('.formulier-kop').textContent).toBe('Wat bedoel je precies?')
  })

  it('zet met Tab eerst de vragen, dan "Antwoorden bevestigen" als laatste', async () => {
    const blok = await render({ status: 'open', onVerstuur: vi.fn(() => true), ...OUDE_PROP })
    expect(tabVolgorde(blok).map(naamVan).map((n, i) => n || tabVolgorde(blok)[i].textContent)).toEqual([
      'Hogeschool Utrecht', 'Bachelor', 'Master', 'Anders', 'Antwoorden bevestigen',
    ])
    const submit = blok.querySelector('button[type="submit"]')
    expect(submit.closest('form')).toBe(blok.querySelector('form'))
    geenAndersFormuleren(blok)
  })

  it('heeft ingeklapt "Wijzig" als laatste tabstop, en bij Wijzig "Annuleren" (#1312)', async () => {
    const antwoord = { scope: { keuze: 'Hogeschool Utrecht' }, niveau: { keuzes: ['Bachelor'] } }
    const blok = await render({ status: 'beantwoord', antwoord, wijzigbaar: true, onVerstuur: vi.fn(() => true), ...OUDE_PROP })
    expect(tabVolgorde(blok).map(el => el.textContent)).toEqual(['Wijzig'])
    geenAndersFormuleren(blok)

    await act(async () => [...blok.querySelectorAll('button')].find(b => b.textContent === 'Wijzig').click())
    expect(tabVolgorde(blok).at(-1).textContent).toBe('Annuleren')
    expect(tabVolgorde(blok).at(-2).textContent).toBe('Antwoorden bevestigen')
    geenAndersFormuleren(blok)
  })

  it.each([['voorbij'], ['verlopen']])('heeft %s geen enkele knop (#1312)', async status => {
    const blok = await render({ status, onVerstuur: vi.fn(), ...OUDE_PROP })
    expect(blok.querySelectorAll('button')).toHaveLength(0)
    geenAndersFormuleren(blok)
  })

  it('zet bij Anders een benoemd tekstveld erbij, en bevestigt niet met een leeg veld', async () => {
    const onVerstuur = vi.fn(() => true)
    const blok = await render({ status: 'open', onVerstuur })
    expect(blok.querySelector('input[type="text"]')).toBeNull()
    const anders = [...blok.querySelectorAll('fieldset')[0].querySelectorAll('input')].find(i => naamVan(i) === 'Anders')
    await act(async () => anders.click())

    const veld = blok.querySelector('input[type="text"]')
    expect(naamVan(veld)).toBe("Anders: Over welke 'Utrecht' gaat je vraag?")
    expect(veld.maxLength).toBe(300)

    await act(async () => blok.querySelector('form').requestSubmit())
    expect(onVerstuur).not.toHaveBeenCalled()
    expect(veld.getAttribute('aria-invalid')).toBe('true')
    expect(document.getElementById(veld.getAttribute('aria-describedby')).textContent).toMatch(/Anders/)
    expect(document.activeElement).toBe(veld)

    await verander(veld, 'de gemeente')
    await act(async () => blok.querySelector('form').requestSubmit())
    expect(onVerstuur).toHaveBeenCalledOnce()
    expect(onVerstuur).toHaveBeenCalledWith({ scope: { anders: 'de gemeente' }, niveau: { keuzes: ['Bachelor'] } })
  })

  it('bevestigt niet terwijl er een beurt loopt', async () => {
    const onVerstuur = vi.fn(() => true)
    const blok = await render({ status: 'open', onVerstuur, busy: true })
    expect(blok.querySelector('button[type="submit"]').disabled).toBe(true)
    await act(async () => blok.querySelector('form').requestSubmit())
    expect(onVerstuur).not.toHaveBeenCalled()
  })

  it('toont beantwoord een overzicht; Wijzig alleen als het nog open is', async () => {
    const antwoord = { scope: { keuze: 'Universiteit Utrecht' }, niveau: { keuzes: ['Bachelor', 'Master'], anders: 'pre-master' } }
    let blok = await render({ status: 'beantwoord', antwoord, wijzigbaar: true, onVerstuur: vi.fn() })
    expect(blok.querySelector('form')).toBeNull()
    expect([...blok.querySelectorAll('.formulier-overzicht li')].map(li => li.textContent)).toEqual([
      'Instelling of woonplaats: Universiteit Utrecht',
      'Niveau: Bachelor, Master, pre-master',
    ])
    expect([...blok.querySelectorAll('button')].map(b => b.textContent)).toEqual(['Wijzig'])
    await act(async () => root.unmount())
    container.remove()

    blok = await render({ status: 'beantwoord', antwoord, wijzigbaar: false, onVerstuur: vi.fn() })
    expect(blok.querySelectorAll('button')).toHaveLength(0)
  })

  it('opent bij Wijzig met de eerdere keuzes, en Annuleren klapt weer in', async () => {
    const antwoord = { scope: { anders: 'de gemeente' }, niveau: { keuzes: ['Master'] } }
    const blok = await render({ status: 'beantwoord', antwoord, wijzigbaar: true, onVerstuur: vi.fn(() => true) })
    await act(async () => [...blok.querySelectorAll('button')].find(b => b.textContent === 'Wijzig').click())

    expect([...blok.querySelectorAll('input:checked')].map(naamVan)).toEqual(['Anders', 'Master'])
    expect(blok.querySelector('input[type="text"]').value).toBe('de gemeente')
    expect(document.activeElement).toBe(blok.querySelector('input:checked'))

    await act(async () => [...blok.querySelectorAll('button')].find(b => b.textContent === 'Annuleren').click())
    expect(blok.querySelector('form')).toBeNull()
    expect(document.activeElement).toBe(blok)
  })

  it('is verlopen niet in te vullen en zegt dat', async () => {
    const blok = await render({ status: 'verlopen', onVerstuur: vi.fn() })
    expect(blok.querySelector('form')).toBeNull()
    expect(blok.querySelector('input')).toBeNull()
    expect(blok.querySelector('[role="status"]').textContent).toBe('Dit formulier is niet meer open. Stel je vraag opnieuw.')
    expect([...blok.querySelectorAll('.formulier-vragenlijst li')].map(li => li.textContent)).toEqual([
      "Over welke 'Utrecht' gaat je vraag?", 'Welke opleidingsniveaus?',
    ])
    expect(blok.querySelectorAll('button')).toHaveLength(0)
    expect(document.activeElement).not.toBe(blok)
  })

  it.each([['open'], ['beantwoord'], ['verlopen']])('heeft geen axe-overtredingen (%s)', async status => {
    const antwoord = { scope: { keuze: 'Hogeschool Utrecht' }, niveau: { keuzes: ['Bachelor'] } }
    const blok = await render({ status, antwoord, wijzigbaar: true, onVerstuur: vi.fn(() => true) })
    if (status === 'open') {
      const anders = [...blok.querySelectorAll('input')].find(i => naamVan(i) === 'Anders')
      await act(async () => anders.click())
    }
    const { violations } = await axe.run(container, { rules: { region: { enabled: false } } })
    expect(violations.map(v => v.id)).toEqual([])
  })
})

// #1384: twee formulieren in één gesprek heetten allebei "Wat bedoel je precies?" (axe: landmark-unique). De naam van
// het blok noemt nu de vraag waar het bij hoort; de zichtbare kop blijft.
describe('naam van het formulier (#1384)', () => {
  it.each([['open'], ['beantwoord'], ['verlopen']])('noemt de vraag van de gebruiker (%s)', async status => {
    const antwoord = { scope: { keuze: 'Hogeschool Utrecht' }, niveau: { keuzes: ['Bachelor'] } }
    const blok = await render({ status, antwoord, onVerstuur: vi.fn(() => true), vraag: 'Hoeveel studenten in Utrecht?' })
    expect(blok.getAttribute('aria-label')).toBe('Verduidelijking bij: Hoeveel studenten in Utrecht?')
    expect(blok.hasAttribute('aria-labelledby')).toBe(false)
    expect(blok.querySelector('.formulier-kop').textContent).toBe('Wat bedoel je precies?')
  })

  it('noemt zonder vraag de eerste vraag van het formulier', async () => {
    const blok = await render({ status: 'open', onVerstuur: vi.fn(() => true) })
    expect(blok.getAttribute('aria-label')).toBe("Verduidelijking bij: Over welke 'Utrecht' gaat je vraag?")
  })

  it('valt zonder enige vraag terug op de kop', async () => {
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
    const leeg = { ...FORMULIER, vragen: [] }
    await act(async () => { root.render(createElement(VerduidelijkingsFormulier, { formulier: leeg, status: 'verlopen' })) })
    expect(container.querySelector('.formulier').getAttribute('aria-label')).toBe('Wat bedoel je precies?')
  })

  it('geeft twee formulieren in één gesprek elk een eigen naam: geen landmark-unique', async () => {
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
    const tweede = formulierUit({
      id: 'f2',
      vragen: [{ sleutel: 'jaar', kop: 'Jaar', vraag: 'Welk jaar bedoel je?', opties: [{ label: '2024', aanbevolen: true }] }],
    })
    await act(async () => {
      root.render(createElement('main', null, createElement('h1', null, 'Chat'),
        createElement(VerduidelijkingsFormulier, { formulier: FORMULIER, status: 'verlopen', vraag: 'Studenten in Utrecht?' }),
        createElement(VerduidelijkingsFormulier, { formulier: tweede, status: 'verlopen', vraag: 'En de uitval?' })))
    })
    const namen = [...container.querySelectorAll('.formulier')].map(b => b.getAttribute('aria-label'))
    expect(new Set(namen).size).toBe(2)
    const { violations } = await axe.run(container, { rules: { region: { enabled: false } } })
    expect(violations.map(v => v.id)).toEqual([])
  })
})
