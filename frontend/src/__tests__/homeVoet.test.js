// @vitest-environment jsdom
// #650: de disclaimer en de licentieregel onder de homepage hadden een inline font-size van .75rem (11,25 px). Een
// inline stijl wint van de telefoonregel van #613, dus de maat staat nu in de stylesheet, op de klassen.
// #1094 (besluit #1183): de licentieregel noemt EUPL-1.2 voor de code en de licentie van de bron voor data en teksten,
// en de referentie heeft de titel van CITATION.cff, het jaar, de appversie uit /version en het adres.
import { describe, it, expect, afterEach, beforeEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import HomePage from '../pages/HomePage'
import { fetchVersion } from '../api'
import { vergeetAppVersie } from '../hooks/useAppVersie'

vi.mock('../api', () => ({ fetchCatalogCounts: () => new Promise(() => {}), fetchVersion: vi.fn() }))

globalThis.IS_REACT_ACT_ENVIRONMENT = true

let root
let container

beforeEach(() => {
  vergeetAppVersie()
  fetchVersion.mockReset()
  fetchVersion.mockResolvedValue({ version: '2.8.0' })
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
})

async function toon() {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(MemoryRouter, null, createElement(HomePage))) })
}

const licentie = () => container.querySelector('.home-licentie')
const referentie = () => licentie().querySelector('[data-onderdeel="referentie"]').textContent

function citatieTitel() {
  const cff = readFileSync(join(__dirname, '..', '..', '..', 'CITATION.cff'), 'utf8')
  return cff.match(/^title:\s*(.+)$/m)[1].trim().replace(/^["']|["']$/g, '')
}

describe('licentie en referentie in de voet (#1094)', () => {
  it('noemt EUPL-1.2 voor de code en apart de licentie van de bron voor data en teksten', async () => {
    await toon()
    const tekst = licentie().textContent
    expect(tekst).toContain('De code van openEDUdata+ valt onder de EUPL-1.2.')
    expect(tekst).toContain('De getoonde data en teksten volgen de licentie van hun bron, bijvoorbeeld CC BY 4.0 bij CBS en UWV.')
    const links = [...licentie().querySelectorAll('a')].map(a => a.getAttribute('href'))
    expect(links).toEqual(['https://eupl.eu/1.2/nl/', 'https://creativecommons.org/licenses/by/4.0/deed.nl', '/licenties.md'])
    expect(licentie().innerHTML).not.toMatch(/by-?sa|ShareAlike|GelijkDelen/i)
  })

  it('linkt naar het licentieoverzicht van de meegeleverde npm-pakketten', async () => {
    await toon()
    const link = [...licentie().querySelectorAll('a')].find(a => a.getAttribute('href') === '/licenties.md')
    expect(link.textContent).toBe('licentieoverzicht')
    expect(licentie().textContent).toContain('De meegeleverde softwarepakketten van derden staan met hun licentie in het licentieoverzicht.')
  })

  it('heeft de titel van CITATION.cff, het jaar, de versie en het adres in de referentie', async () => {
    await toon()
    const ref = referentie()
    expect(ref).toContain(`CEDA (${new Date().getFullYear()}). ${citatieTitel()} (versie 2.8.0).`)
    expect(ref).toContain(window.location.origin)
    expect(ref).toBe(`AI en data waarde(n)vol inzetten: CEDA (${new Date().getFullYear()}). openEDUdata+ (versie 2.8.0). Utrecht: Npuls. ${window.location.origin}`)
  })

  it('laat de versie weg als /version niet antwoordt', async () => {
    fetchVersion.mockRejectedValue(new Error('offline'))
    await toon()
    expect(referentie()).toBe(`AI en data waarde(n)vol inzetten: CEDA (${new Date().getFullYear()}). openEDUdata+. Utrecht: Npuls. ${window.location.origin}`)
  })
})

describe('homepage-footer (#650)', () => {
  it('zet de disclaimer en de licentieregel niet in een inline lettergrootte', async () => {
    await toon()
    for (const kiezer of ['.home-disclaimer', '.home-licentie']) {
      const p = container.querySelector(kiezer)
      expect(p, kiezer).not.toBeNull()
      expect(p.style.fontSize, kiezer).toBe('')
    }
  })
})
