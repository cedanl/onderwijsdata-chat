// @vitest-environment jsdom
// Navigatie rond rapporten (#1631, #1632) en de rapportkaart (#1652, #1653). De dashboards: dashboardGeschiedenis.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act, Fragment } from 'react'
import { createRoot } from 'react-dom/client'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'

const server = vi.hoisted(() => ({ resolve: null, local: [] }))
vi.mock('../workbooks', () => ({
  getWorkbooks: () => server.local,
  getWorkbookType: (wb) => wb.type,
  deleteWorkbook: vi.fn(() => Promise.resolve()),
  isVolledig: () => true,
  loadWorkbook: vi.fn(() => new Promise(() => {})),
  loadWorkbooksFromServer: () => new Promise(r => { server.resolve = r }),
}))
vi.mock('../components/WorkbookViewer', () => ({
  default: ({ workbook, onBack, backLabel }) => createElement(Fragment, null,
    createElement('h1', { className: 'wb-viewer-heading', tabIndex: -1 }, workbook.title),
    createElement('button', { type: 'button', 'data-testid': 'back', onClick: onBack }, `← ${backLabel}`),
  ),
}))
// Een kaart op het scherm met een geladen miniatuur: het echte iframe, zodat de test ziet wat de kaart ervan maakt.
vi.mock('../hooks/useMiniatuur', () => ({
  useInBeeld: () => true,
  useMiniatuurSchaal: () => 0.3,
  MINIATUUR_BREEDTE: 960,
  MINIATUUR_HOOGTE: 520,
}))

import RapportenPage from '../pages/RapportenPage'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const RAPPORTEN = [
  { id: 'wb-1', type: 'report', title: 'Instroom Verpleegkunde', description: 'Rapport door x', createdAt: '2026-10-01T00:00:00Z', htmlContent: '<p>a</p>' },
  { id: 'wb-2', type: 'report', title: 'Uitval mbo', description: 'Rapport door x', createdAt: '2026-10-02T00:00:00Z', htmlContent: '<p>b</p>' },
]

let root
let container
let router

// De navigatiebalk en de browser in het klein: `ga('/rapporten')` is een klik op "Rapporten", `ga(-1)` de terugknop.
async function render(entries) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => {
    router = createMemoryRouter([
      { path: '/rapporten', element: createElement(RapportenPage, { settings: {} }) },
      { path: '*', element: createElement('p', { 'data-testid': 'elders' }, 'Elders') },
    ], { initialEntries: entries, initialIndex: entries.length - 1 })
    root.render(createElement(RouterProvider, { router }))
  })
  await act(async () => { server.resolve?.(RAPPORTEN) })
}

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  server.local = []
  server.resolve = null
  localStorage.clear()
  vi.clearAllMocks()
})

const galerij = () => container.querySelector('.wb-gallery-title')
const viewer = () => container.querySelector('.wb-viewer-heading')
const plek = () => router.state.location.pathname + router.state.location.search
const link = id => container.querySelector(`.wb-grid .wb-card-link[data-wb-id="${id}"]`)
const klik = async el => { await act(async () => { el.click() }) }
const ga = async doel => { await act(async () => { await router.navigate(doel) }) }

describe('"Rapporten" in de navigatiebalk terwijl een rapport open is (#1631)', () => {
  it('toont de galerij na een rapport uit de galerij (?id=), met de focus op de kop', async () => {
    await render(['/rapporten'])
    await klik(link('wb-1'))
    expect(viewer()).not.toBeNull()

    await ga('/rapporten')

    expect(viewer()).toBeNull()
    expect(galerij().textContent).toBe('Rapporten')
    expect(container.textContent).toContain('2 rapporten')
    expect(container.querySelector('input[type="search"]')).not.toBeNull()
    expect(document.activeElement).toBe(galerij())
  })

  it('toont de galerij na een rapport via een directe link', async () => {
    await render(['/rapporten?id=wb-2'])
    expect(viewer()?.textContent).toBe('Uitval mbo')

    await ga('/rapporten')

    expect(viewer()).toBeNull()
    expect(document.activeElement).toBe(galerij())
  })

  it('toont de galerij na een rapport dat net uit de chat kwam (navigatiestate)', async () => {
    await render([{ pathname: '/rapporten', state: { pendingWorkbook: RAPPORTEN[0] } }])
    expect(viewer()?.textContent).toBe('Instroom Verpleegkunde')

    await ga('/rapporten')

    expect(viewer()).toBeNull()
    expect(galerij()).not.toBeNull()
    expect(document.activeElement).toBe(galerij())
  })
})

describe('geschiedenis van de rapporten (#1632)', () => {
  it('galerij -> rapport -> terug toont de galerij', async () => {
    await render(['/chat', '/rapporten'])
    await klik(link('wb-2'))
    expect(plek()).toBe('/rapporten?id=wb-2')

    await ga(-1)

    expect(plek()).toBe('/rapporten')
    expect(viewer()).toBeNull()
    expect(galerij()).not.toBeNull()
  })

  it('vooruit opent het rapport weer', async () => {
    await render(['/chat', '/rapporten'])
    await klik(link('wb-2'))
    await ga(-1)
    await ga(1)

    expect(viewer()?.textContent).toBe('Uitval mbo')
  })

  it('"← Rapporten" gaat naar de galerij zonder lus: een tweede terug verlaat de galerij', async () => {
    await render(['/chat', '/rapporten'])
    await klik(link('wb-2'))
    await klik(container.querySelector('[data-testid="back"]'))

    expect(plek()).toBe('/rapporten')
    expect(viewer()).toBeNull()
    expect(document.activeElement).toBe(link('wb-2'))

    await ga(-1)
    expect(container.querySelector('[data-testid="elders"]')).not.toBeNull()
  })

  it('"← Rapporten" na een directe link vervangt het rapport door de galerij', async () => {
    await render(['/chat', '/rapporten?id=wb-1'])
    await klik(container.querySelector('[data-testid="back"]'))
    expect(plek()).toBe('/rapporten')
    expect(galerij()).not.toBeNull()

    await ga(-1)
    expect(container.querySelector('[data-testid="elders"]')).not.toBeNull()
  })

  it('een nieuw rapport uit de chat geeft geen extra geschiedenisregel', async () => {
    await render(['/chat', { pathname: '/rapporten', state: { pendingWorkbook: RAPPORTEN[0] } }])
    expect(viewer()?.textContent).toBe('Instroom Verpleegkunde')
    await klik(container.querySelector('[data-testid="back"]'))
    expect(galerij()).not.toBeNull()

    await ga(-1)
    expect(container.querySelector('[data-testid="elders"]')).not.toBeNull()
  })
})

describe('de rapportkaart (#1652, #1653)', () => {
  const kaarten = () => [...container.querySelectorAll('.wb-grid .wb-card[data-wb-id]')]

  it('heeft geen knop, link of iframe binnen een link', async () => {
    await render(['/rapporten'])
    expect(kaarten()).toHaveLength(2)
    expect(container.querySelectorAll('a.wb-card')).toHaveLength(0)
    expect(container.querySelectorAll('a button, a a, a iframe')).toHaveLength(0)
  })

  it('heeft een link met de titel als naam, één keer, zonder Favoriet of Verwijder', async () => {
    await render(['/rapporten'])
    for (const kaart of kaarten()) {
      const a = kaart.querySelectorAll('a')
      expect(a).toHaveLength(1)
      const titel = RAPPORTEN.find(r => r.id === kaart.dataset.wbId).title
      expect(a[0].textContent).toBe(titel)
      expect(a[0].getAttribute('aria-label')).toBeNull()
    }
  })

  it('toont de miniatuur als beeld: inert, aria-hidden en het iframe zonder Tab-stop', async () => {
    await render(['/rapporten'])
    for (const kaart of kaarten()) {
      const thumb = kaart.querySelector('.wb-card-thumb')
      expect(thumb.getAttribute('aria-hidden')).toBe('true')
      expect(thumb.hasAttribute('inert')).toBe(true)
      const iframe = thumb.querySelector('iframe')
      expect(iframe).not.toBeNull()
      expect(iframe.getAttribute('tabindex')).toBe('-1')
      expect(iframe.getAttribute('aria-hidden')).toBe('true')
    }
  })

  it('Favoriet en Verwijder zijn knoppen naast de link en openen geen rapport', async () => {
    await render(['/rapporten'])
    const kaart = kaarten().find(k => k.dataset.wbId === 'wb-1')
    await klik(kaart.querySelector('.wb-fav-btn'))
    expect(viewer()).toBeNull()
    expect(kaart.querySelector('.wb-fav-btn').getAttribute('aria-pressed')).toBe('true')

    await klik(kaart.querySelector('.wb-delete-btn'))
    expect(viewer()).toBeNull()
    expect(container.textContent).toContain('Weet je zeker dat je dit rapport wilt verwijderen?')
  })

  it('opent het rapport met een klik op de link', async () => {
    await render(['/rapporten'])
    await klik(link('wb-1'))
    expect(viewer()?.textContent).toBe('Instroom Verpleegkunde')
  })
})
