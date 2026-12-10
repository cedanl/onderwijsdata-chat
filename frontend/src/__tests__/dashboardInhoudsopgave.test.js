// @vitest-environment jsdom
// #1507, #1539: één inhoudsopgave voor de vier dashboards, met een link per hoofdsectie die rendert; #1538: de
// samenvatting erboven. Een klik brengt de kop in beeld en zet de focus erop, zonder de `?id=` van de gedeelde link
// (#1071) te veranderen.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import dashboards from './fixtures/dashboards.json'
import opleidingen from './fixtures/dashboardOpleidingen.json'
import { AANBOD_VRAAG_DUIDING } from './fixtures/aanbodVraagDuiding.js'

vi.mock('react-chartjs-2', () => ({ Bar: () => null, Line: () => null }))
vi.mock('react-plotly.js', () => ({ default: () => null }))

const payloads = {}
vi.mock('../api', async importOriginal => ({
  ...(await importOriginal()),
  fetchDashboardData: vi.fn(async endpoint => payloads[endpoint] ?? {}),
}))

import { Inhoudsopgave, MIN_SECTIES, SECTIE } from '../components/dashboards/shared/inhoudsopgave'
import { SectionHeader } from '../components/dashboards/shared/shell'
import { InlineDashboardMijnInstelling } from '../components/dashboards/mijn-instelling/index'
import { InlineDashboardNationaal } from '../components/dashboards/nationaal/index'
import { InlineDashboardArbeidsmarkt } from '../components/dashboards/arbeidsmarkt-consolidated/index'
import { InlineDashboardOpleidingen } from '../components/dashboards/opleidingen/index'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} }
globalThis.ResizeObserver ??= class { observe() {} disconnect() {} }

let root
let container
afterEach(() => {
  act(() => root?.unmount())
  container?.remove()
  root = container = undefined
  for (const k of Object.keys(payloads)) delete payloads[k]
  vi.restoreAllMocks()
})

async function toon(element) {
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(element) })
  await act(async () => { await new Promise(r => setTimeout(r, 0)) })
}

const links = () => [...container.querySelectorAll('nav[aria-label="Inhoudsopgave"] a')]
const linkTeksten = () => links().map(a => a.textContent)

const SECTIES = [
  { id: 'sectie-a', titel: 'Kerncijfers' },
  { id: 'sectie-b', titel: 'Diplomering' },
  { id: 'sectie-c', titel: 'Toelating', toon: false },
  { id: 'sectie-d', titel: 'Sectoren', toon: true },
]

describe('Inhoudsopgave', () => {
  it('geeft één link per sectie die rendert, geen voor een sectie zonder data', async () => {
    await toon(createElement(Inhoudsopgave, { secties: SECTIES }))
    expect(linkTeksten()).toEqual(['Kerncijfers', 'Diplomering', 'Sectoren'])
    expect(links().map(a => a.getAttribute('href'))).toEqual(['#sectie-a', '#sectie-b', '#sectie-d'])
    expect(container.textContent).not.toContain('Toelating')
  })

  it(`staat er pas vanaf ${MIN_SECTIES} secties`, async () => {
    await toon(createElement(Inhoudsopgave, { secties: SECTIES.slice(0, 3) }))
    expect(container.querySelector('nav')).toBeNull()
  })

  it('SectionHeader neemt een optioneel id aan; de kop kan dan de focus krijgen', async () => {
    await toon(createElement('div', null,
      createElement(SectionHeader, { title: 'Met id', id: 'sectie-x' }),
      createElement(SectionHeader, { title: 'Zonder id' })))
    const [met, zonder] = container.querySelectorAll('h2')
    expect(met.id).toBe('sectie-x')
    expect(met.tabIndex).toBe(-1)
    expect(zonder.hasAttribute('id')).toBe(false)
    expect(zonder.hasAttribute('tabindex')).toBe(false)
  })

  it('een klik brengt de kop in beeld, zet de focus erop en laat de URL staan', async () => {
    window.history.replaceState(null, '', '/dashboards?id=__builtin_mijn_instelling__')
    const scroll = vi.fn()
    Element.prototype.scrollIntoView = scroll
    await toon(createElement('div', null,
      createElement(Inhoudsopgave, { secties: [
        { id: 'sectie-a', titel: 'A' }, { id: 'sectie-b', titel: 'B' }, { id: 'sectie-c', titel: 'C' },
      ] }),
      createElement(SectionHeader, { title: 'A', id: 'sectie-a' }),
      createElement(SectionHeader, { title: 'B', id: 'sectie-b' }),
      createElement(SectionHeader, { title: 'C', id: 'sectie-c' })))

    const klik = new MouseEvent('click', { bubbles: true, cancelable: true })
    act(() => { links()[1].dispatchEvent(klik) })

    const kop = document.getElementById('sectie-b')
    expect(scroll).toHaveBeenCalledTimes(1)
    expect(scroll.mock.contexts[0]).toBe(kop)
    expect(document.activeElement).toBe(kop)
    expect(klik.defaultPrevented).toBe(true)
    expect(window.location.search).toBe('?id=__builtin_mijn_instelling__')
    expect(window.location.hash).toBe('')
    delete Element.prototype.scrollIntoView
  })
})

// Op elk dashboard: de samenvatting, dan de inhoudsopgave, dan de eerste sectie; elke link wijst naar een kop die er
// staat, en die kop heeft de linktekst als naam.
function controleerVolgorde(verwacht) {
  const samenvatting = container.querySelector('section[aria-label="Samenvatting"]')
  const nav = container.querySelector('nav[aria-label="Inhoudsopgave"]')
  const eersteKop = container.querySelector('h2')
  expect(samenvatting).not.toBeNull()
  expect(samenvatting.querySelectorAll('p').length).toBeGreaterThanOrEqual(1)
  expect(samenvatting.querySelectorAll('p').length).toBeLessThanOrEqual(3)
  expect(nav).not.toBeNull()
  expect(samenvatting.compareDocumentPosition(nav) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(nav.compareDocumentPosition(eersteKop) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(linkTeksten()).toEqual(verwacht)
  for (const a of links()) {
    const kop = container.querySelector(a.getAttribute('href'))
    expect(kop?.tagName).toBe('H2')
    expect(kop.textContent).toBe(a.textContent)
    expect(kop.tabIndex).toBe(-1)
  }
}

describe('de vier dashboards gebruiken dezelfde inhoudsopgave', () => {
  it('Mijn instelling: de hoofdsecties die er zijn, en de zin noemt het getal van de tegel', async () => {
    payloads['/api/dashboard/regio'] = dashboards.regio
    payloads['/api/dashboard/rendement'] = dashboards.rendement
    await toon(createElement(InlineDashboardMijnInstelling, { instelling: 'Hogeschool Utrecht' }))
    controleerVolgorde(['Kerncijfers', 'Instroom en demografie', 'Diplomering', 'Sectoren', 'Gender en diversiteit'])
    const tegel = [...container.querySelectorAll('.kpi-card')].find(k => k.textContent.startsWith('Ingeschrevenen 2025/26'))
    const getal = tegel.querySelector('.kpi-value').textContent
    expect(container.querySelector('section[aria-label="Samenvatting"]').textContent).toContain(`2025/26 ${getal} ingeschrevenen`)
  })

  it('Landelijk: Positie per sector, Marktaandeel, Trend, Ranking', async () => {
    payloads['/api/dashboard/nationaal'] = dashboards.nationaal
    await toon(createElement(InlineDashboardNationaal, { instelling: 'Hogeschool Utrecht' }))
    controleerVolgorde(['Positie per sector', 'Marktaandeel', 'Trend', 'Ranking'])
  })

  it('Arbeidsmarkt: de zes secties, met ROA en vacatures uit de regiolading', async () => {
    payloads['/api/dashboard/arbeidsmarktmatch'] = { ...dashboards.arbeidsmarktmatch, aanbod_vraag_duiding: AANBOD_VRAAG_DUIDING }
    payloads['/api/dashboard/regio'] = dashboards.regio
    await toon(createElement(InlineDashboardArbeidsmarkt, { instelling: 'Hogeschool Utrecht' }))
    controleerVolgorde([
      'Arbeidsmarktperspectief tot 2030 per sector (ROA)', 'Aanbod en vraag', 'Arbeidsmarktpositie', 'Landelijk referentiekader (ROA)',
      'Arbeidsmarktprognose tot 2030 (ROA)', 'Vacatureaanbod in de provincie',
    ])
  })

  it('Arbeidsmarkt zonder ROA: geen link naar de ROA-secties', async () => {
    payloads['/api/dashboard/arbeidsmarktmatch'] = { ...dashboards.arbeidsmarktmatch, aanbod_vraag_duiding: AANBOD_VRAAG_DUIDING }
    payloads['/api/dashboard/regio'] = { ...dashboards.regio, arbeidsmarkt_roa: {}, arbeidsmarkt_prognose: {} }
    await toon(createElement(InlineDashboardArbeidsmarkt, { instelling: 'Hogeschool Utrecht' }))
    expect(linkTeksten()).not.toContain('Landelijk referentiekader (ROA)')
    expect(linkTeksten()).not.toContain('Arbeidsmarktprognose tot 2030 (ROA)')
    expect(document.getElementById(SECTIE.roa)).toBeNull()
  })

  it('Opleidingen: Overzicht, Opleidingen, Arbeidsmarkt, Toelating', async () => {
    payloads['/api/dashboard/opleidingen'] = opleidingen.hbo
    await toon(createElement(InlineDashboardOpleidingen, { instelling: 'Hogeschool Utrecht' }))
    const verwacht = ['Overzicht', 'Opleidingen', 'Arbeidsmarkt', 'Toelating']
      .filter(t => t !== 'Toelating' || opleidingen.hbo.numerus_fixus?.length)
    controleerVolgorde(verwacht)
  })

  it('Opleidingen zonder numerus fixus: geen link naar Toelating', async () => {
    payloads['/api/dashboard/opleidingen'] = { ...opleidingen.hbo, numerus_fixus: [] }
    await toon(createElement(InlineDashboardOpleidingen, { instelling: 'Hogeschool Utrecht' }))
    expect(linkTeksten()).toEqual(['Overzicht', 'Opleidingen', 'Arbeidsmarkt'])
  })
})
