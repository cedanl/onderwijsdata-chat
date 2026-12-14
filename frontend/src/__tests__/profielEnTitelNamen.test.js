// @vitest-environment jsdom
// #1658: de profielknop zegt dat hij naar Instellingen gaat, met de zichtbare tekst voorop (WCAG 2.5.3), en de kop van
// een eigen rapport bevat alleen de titel; bewerken gaat via een eigen knop "Titel bewerken".
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'

vi.mock('../api', async importOriginal => ({ ...(await importOriginal()), fetchFeedbackGiven: vi.fn().mockResolvedValue(false) }))
vi.mock('../workbooks', async importOriginal => ({ ...(await importOriginal()), updateWorkbook: vi.fn().mockResolvedValue({}) }))
vi.mock('../components/dashboards', () => ({
  InlineDashboardMijnInstelling: () => null, InlineDashboardArbeidsmarkt: () => null, InlineDashboardNationaal: () => null,
}))

import Nav from '../components/Nav'
import WorkbookViewer from '../components/WorkbookViewer'
import { BUILTIN_NATIONAAL } from '../workbooks'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
window.matchMedia ??= q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

let root
let container

async function render(element) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(element) })
}

afterEach(async () => {
  await act(async () => root.unmount())
  container.remove()
})

const naamVan = el => el.getAttribute('aria-label') ?? el.textContent.trim()
const knopMetNaam = patroon => [...container.querySelectorAll('button')].find(b => patroon.test(naamVan(b)))

describe('profielknop (#1658)', () => {
  const renderNav = props => render(createElement(MemoryRouter, null,
    createElement(Nav, { user: 'Tester', onLogout: vi.fn(), onOpenSettings: vi.fn(), ...props })))

  it('heet "<naam>, Instellingen"', async () => {
    await renderNav()
    const knop = container.querySelector('.navbar-profile-btn')
    expect(naamVan(knop)).toBe('Tester, Instellingen')
    expect(knopMetNaam(/Instellingen/)).toBe(knop)
  })

  it('begint met de zichtbare tekst, ook met een instelling', async () => {
    await renderNav({ instelling: 'Hogeschool Utrecht' })
    const knop = container.querySelector('.navbar-profile-btn')
    // De zichtbare tekst staat in twee regels: eerst de instelling, dan de naam; de naam volgt die volgorde.
    expect(knop.textContent).toBe('Hogeschool UtrechtTester')
    expect(naamVan(knop)).toBe('Hogeschool Utrecht Tester, Instellingen')
  })
})

describe('titel van een rapport (#1658)', () => {
  const rapport = { id: 'wb-1', type: 'report', title: 'Instroom hbo', htmlContent: '<p>rapport</p>' }

  it('heeft een kop met alleen de titel en een aparte knop "Titel bewerken"', async () => {
    await render(createElement(WorkbookViewer, { workbook: rapport, onBack: vi.fn(), onUpdate: vi.fn() }))
    const kop = container.querySelector('h1.wb-viewer-heading')
    expect(kop.textContent).toBe('Instroom hbo')
    expect(kop.querySelector('button, [role="button"], [tabindex="0"]')).toBeNull()
    const knop = knopMetNaam(/bewerken/)
    expect(knop).toBeDefined()
    expect(naamVan(knop)).toBe('Titel bewerken')
    expect(knop.tagName).toBe('BUTTON')
    expect(knop.getAttribute('type')).toBe('button')
  })

  it('start het bewerken met de knop, en zet de focus daarna terug op de knop', async () => {
    await render(createElement(WorkbookViewer, { workbook: rapport, onBack: vi.fn(), onUpdate: vi.fn() }))
    // Een <button> zet Enter en Spatie zelf om in een klik; jsdom doet dat niet, de klik staat er hier voor.
    await act(async () => { knopMetNaam(/bewerken/).click() })
    const invoer = container.querySelector('input.wb-viewer-title')
    expect(invoer).not.toBeNull()
    await act(async () => { await new Promise(r => setTimeout(r, 0)) })
    expect(document.activeElement).toBe(invoer)
    await act(async () => { invoer.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })) })
    await act(async () => { await new Promise(r => setTimeout(r, 0)) })
    expect(container.querySelector('input.wb-viewer-title')).toBeNull()
    expect(document.activeElement).toBe(knopMetNaam(/bewerken/))
  })

  it('laat klikken op de titel nog steeds het bewerken starten', async () => {
    await render(createElement(WorkbookViewer, { workbook: rapport, onBack: vi.fn(), onUpdate: vi.fn() }))
    await act(async () => { container.querySelector('span.wb-viewer-title').click() })
    expect(container.querySelector('input.wb-viewer-title')).not.toBeNull()
  })

  it('geeft een vast dashboard geen bewerkknop', async () => {
    await render(createElement(WorkbookViewer, { workbook: BUILTIN_NATIONAAL, onBack: vi.fn(), onUpdate: vi.fn() }))
    expect(knopMetNaam(/bewerken/)).toBeUndefined()
    expect(container.querySelector('h1.wb-viewer-heading [role="button"]')).toBeNull()
  })
})
