// @vitest-environment jsdom
// #1361: op een telefoon openen "Instellingen" en "Gebaseerd op open onderwijsdata" een dialoog uit het hamburgermenu.
// Het menu-item verdween bij het sluiten van het menu uit de DOM, useDialog onthield dat item als opener en kon de
// focus bij het sluiten nergens heen geven: hij viel op <body> (WCAG 2.4.3). Nu krijgt de knop "Menu" de focus.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'

vi.mock('../api', async importOriginal => ({
  ...await importOriginal(),
  fetchCatalogCounts: vi.fn().mockResolvedValue({}),
  fetchVersion: vi.fn().mockResolvedValue({}),
}))

import Nav from '../components/Nav'
import { useDialog } from '../hooks/useDialog'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })

// Een dialoog zoals SettingsModal: useDialog, met een knop Sluiten.
function Dialoog({ onClose }) {
  const ref = useDialog(onClose)
  return createElement('div', { ref, role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Instellingen', tabIndex: -1 },
    createElement('button', { type: 'button', onClick: onClose }, 'Sluiten'))
}

// Nav met een App eromheen die de instellingen opent zoals App.jsx dat doet.
function Pagina() {
  const [instellingen, setInstellingen] = useState(false)
  return createElement(MemoryRouter, { initialEntries: ['/chat'] },
    createElement(Nav, { user: 'tester', onLogout: vi.fn(), onOpenSettings: () => setInstellingen(true), dashboardsEnabled: true }),
    instellingen && createElement(Dialoog, { onClose: () => setInstellingen(false) }))
}

let root
let container
afterEach(async () => {
  await act(async () => root.unmount())
  container.remove()
})

async function render() {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(Pagina)) })
}

const menuknop = () => container.querySelector('button[aria-label="Menu"]')
const menu = () => container.querySelector('#navbar-menu')
const item = tekst => [...menu().querySelectorAll('button')].find(b => b.textContent.startsWith(tekst))
const dialoog = () => container.querySelector('[role="dialog"]')
const druk = key => act(async () => { document.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true })) })

// Zoals een toetsenbord: de knop krijgt de focus en wordt geactiveerd.
async function kiesUitMenu(tekst) {
  await act(async () => { menuknop().focus(); menuknop().click() })
  const knop = item(tekst)
  await act(async () => { knop.focus(); knop.click() })
}

describe('focus na een dialoog uit het hamburgermenu (#1361)', () => {
  it('Instellingen, gesloten met Escape: de focus staat op de knop Menu', async () => {
    await render()
    await kiesUitMenu('Instellingen')
    expect(dialoog()).not.toBeNull()
    expect(menu()).toBeNull()
    await druk('Escape')
    expect(dialoog()).toBeNull()
    expect(document.activeElement).toBe(menuknop())
    expect(document.activeElement.getAttribute('aria-label')).toBe('Menu')
  })

  it('Gebaseerd op open onderwijsdata, gesloten met Sluiten: de focus staat op de knop Menu', async () => {
    await render()
    await kiesUitMenu('Gebaseerd op')
    const databronnen = container.querySelector('[role="dialog"][aria-label="Databronnen"]')
    expect(databronnen).not.toBeNull()
    await act(async () => { databronnen.querySelector('button[aria-label="Sluiten"]').click() })
    expect(container.querySelector('[role="dialog"]')).toBeNull()
    expect(document.activeElement).toBe(menuknop())
  })

  it('het menu blijft dicht na de keuze, ook als de focus via de menuknop loopt', async () => {
    await render()
    await kiesUitMenu('Instellingen')
    expect(menu()).toBeNull()
    expect(menuknop().getAttribute('aria-expanded')).toBe('false')
  })

  it('Uitloggen roept de afmelding aan en zet het menu dicht', async () => {
    const onLogout = vi.fn()
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
    await act(async () => {
      root.render(createElement(MemoryRouter, { initialEntries: ['/chat'] },
        createElement(Nav, { user: 'tester', onLogout, onOpenSettings: vi.fn() })))
    })
    await kiesUitMenu('Uitloggen')
    expect(onLogout).toHaveBeenCalledOnce()
    expect(menu()).toBeNull()
  })
})
