// @vitest-environment jsdom
// #1632: een dashboard openen voegt een geschiedenisregel toe; de terugknop van de browser en "← Dashboards" brengen je
// bij de galerij, zonder lus.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'

vi.mock('../api', () => ({
  fetchWorkbooks: vi.fn().mockResolvedValue([]),
  putWorkbook: vi.fn().mockResolvedValue({}),
  deleteWorkbookApi: vi.fn().mockResolvedValue({}),
  fetchDashboardData: vi.fn(() => new Promise(() => {})),
}))
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

import DashboardPage from '../pages/DashboardPage'
import { BUILTIN_NATIONAAL } from '../workbooks'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

let root
let container
let router

async function render(entries) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => {
    router = createMemoryRouter([
      { path: '/dashboards', element: createElement(DashboardPage, { settings: {} }) },
      { path: '*', element: createElement('p', { 'data-testid': 'elders' }, 'Elders') },
    ], { initialEntries: entries, initialIndex: entries.length - 1 })
    root.render(createElement(RouterProvider, { router }))
  })
}

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  localStorage.clear()
})

const kaart = () => container.querySelector(`.wb-card[data-wb-id="${BUILTIN_NATIONAAL.id}"]`)
const plek = () => router.state.location.pathname + router.state.location.search
const elders = () => container.querySelector('[data-testid="elders"]')
const klik = async el => { await act(async () => { el.click() }) }
const ga = async doel => { await act(async () => { await router.navigate(doel) }) }

describe('geschiedenis van de dashboards (#1632)', () => {
  it('galerij -> dashboard -> terug toont de galerij', async () => {
    await render(['/chat', '/dashboards'])
    await klik(kaart())
    expect(plek()).toBe(`/dashboards?id=${BUILTIN_NATIONAAL.id}`)

    await ga(-1)

    expect(plek()).toBe('/dashboards')
    expect(container.querySelector('.wb-gallery-title')?.textContent).toBe('Dashboards')
  })

  it('"← Dashboards" gaat naar de galerij zonder lus: een tweede terug verlaat de galerij', async () => {
    await render(['/chat', '/dashboards'])
    await klik(kaart())
    await klik(container.querySelector('.wb-back-btn'))

    expect(plek()).toBe('/dashboards')
    expect(document.activeElement).toBe(kaart())

    await ga(-1)
    expect(elders()).not.toBeNull()
  })

  it('"← Dashboards" na een directe link vervangt het dashboard door de galerij', async () => {
    await render(['/chat', `/dashboards?id=${BUILTIN_NATIONAAL.id}`])
    await klik(container.querySelector('.wb-back-btn'))
    expect(plek()).toBe('/dashboards')

    await ga(-1)
    expect(elders()).not.toBeNull()
  })
})
