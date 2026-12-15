// @vitest-environment jsdom
import { describe, it, expect, afterEach } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import NotFoundPage from '../pages/NotFoundPage'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

let root
let container

async function renderPage(props) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(MemoryRouter, null, createElement(NotFoundPage, props))) })
}

afterEach(() => {
  act(() => root.unmount())
  container.remove()
})

describe('NotFoundPage (#223)', () => {
  it('says an unknown path does not exist and links back home', async () => {
    await renderPage({})
    expect(container.querySelector('h1').textContent).toBe('Deze pagina bestaat niet (meer)')
    expect(document.title).toBe('Pagina niet gevonden — openEDUdata+')
    expect(container.querySelector('a').getAttribute('href')).toBe('/')
  })

  it('says a switched-off page is not available yet, not that it does not exist', async () => {
    await renderPage({ unavailable: true })
    expect(container.querySelector('h1').textContent).toBe('Nog niet beschikbaar')
    expect(container.textContent).not.toContain('bestaat niet')
    // Only the dashboards route renders this state (#491).
    expect(document.title).toBe('Dashboards — openEDUdata+')
    expect(container.querySelector('a').getAttribute('href')).toBe('/')
  })
})

// #1697: een gebroken link loopt niet dood; naast de startpagina biedt de pagina de chat en de dashboards aan.
describe('NotFoundPage: meer bestemmingen (#1697)', () => {
  const links = () => [...container.querySelectorAll('a')].map(a => [a.textContent, a.getAttribute('href')])

  it('biedt naast de startpagina de chat en, als ze aan staan, de dashboards aan', async () => {
    await renderPage({ dashboardsEnabled: true })
    expect(links()).toEqual([
      ['Terug naar de startpagina', '/'],
      ['Naar de chat', '/chat'],
      ['Naar de dashboards', '/dashboards'],
    ])
  })

  it('laat de dashboardlink weg als de dashboards uit staan', async () => {
    await renderPage({ dashboardsEnabled: false })
    expect(links()).toEqual([['Terug naar de startpagina', '/'], ['Naar de chat', '/chat']])
    await act(async () => root.unmount())
    container.remove()
    await renderPage({})
    expect(container.textContent).not.toContain('dashboards')
  })

  it('heeft in de variant unavailable (uitgezette dashboards) geen dashboardlink', async () => {
    await renderPage({ unavailable: true, dashboardsEnabled: false })
    expect(links()).toEqual([['Terug naar de startpagina', '/'], ['Naar de chat', '/chat']])
  })
})
