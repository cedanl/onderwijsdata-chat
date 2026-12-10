// @vitest-environment jsdom
// Vaste teksten die elke gebruiker ziet, houden zich aan B1: geen zin boven 25 woorden (#1139, #1426). Een zin eindigt
// op `.`, `;` of `:` gevolgd door een hoofdletter; woorden tellen als stukken tussen witruimte. Dezelfde splitsing staat
// in tests/test_zinslengte_vaste_teksten.py voor de teksten uit de backend.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import dashboards from './fixtures/dashboards.json'
import { AANBOD_VRAAG_DUIDING } from './fixtures/aanbodVraagDuiding'

vi.mock('react-chartjs-2', () => ({
  Bar: function BarStub() { return null },
  Line: function LineStub() { return null },
}))
vi.mock('react-plotly.js', () => ({ default: function PlotStub() { return null } }))

const payloads = {}
vi.mock('../api', async importOriginal => ({
  ...(await importOriginal()),
  fetchDashboardData: vi.fn(async endpoint => payloads[endpoint] ?? {}),
}))

import { NIET_GECONTROLEERD } from '../controleRegel'
import { InlineDashboardArbeidsmarkt } from '../components/dashboards'
import { KoppeltabelNoot } from '../components/dashboards/shared/vacatures'
import { RoaSectorSection } from '../components/dashboards/shared/charts-arbeidsmarkt'
import { ARBEIDSMARKT_MBO } from './fixtures/arbeidsmarktMbo'
import MijnGegevensVerwijderen from '../components/MijnGegevensVerwijderen'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }

const MAX_WOORDEN = 25
const ZINSGRENS = /(?<=[.;:])\s+(?=[A-ZÀ-ÖØ-Þ])/u

function zinnen(tekst) {
  return tekst.trim().split(ZINSGRENS).filter(Boolean)
}

function teLang(tekst) {
  return zinnen(tekst)
    .map(zin => [zin.split(/\s+/).filter(Boolean).length, zin])
    .filter(([n]) => n > MAX_WOORDEN)
}

let root
let container

afterEach(() => {
  act(() => root?.unmount())
  container?.remove()
  root = container = undefined
  for (const k of Object.keys(payloads)) delete payloads[k]
})

async function renderIn(element) {
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(element) })
  await act(async () => { await Promise.resolve() })
  return container
}

const tekstenVan = elementen => [...elementen].map(e => e.textContent.replace(/\s+/g, ' ').trim()).filter(Boolean)

describe('zinnen van hoogstens 25 woorden in vaste teksten (#1426)', () => {
  it('de splitsing knipt op punt, puntkomma en dubbele punt voor een hoofdletter', () => {
    expect(zinnen('Een zin. Twee; Drie: Vier: vijf; zes.')).toEqual(['Een zin.', 'Twee;', 'Drie:', 'Vier: vijf; zes.'])
    expect(teLang(`${Array(26).fill('woord').join(' ')}.`)).toHaveLength(1)
  })

  it('de vaste zin onder de controleregel', () => {
    expect(teLang(NIET_GECONTROLEERD)).toEqual([])
    expect(NIET_GECONTROLEERD).toMatch(/^Niet gecontroleerd: of de bron zelf klopt\./)
  })

  it('de noot over de koppeltabel, met en zonder datum', async () => {
    const { koppeltabel } = AANBOD_VRAAG_DUIDING
    for (const k of [koppeltabel, { ...koppeltabel, bijgewerkt: null }]) {
      await renderIn(createElement(KoppeltabelNoot, { koppeltabel: k }))
      const teksten = tekstenVan(container.querySelectorAll('.db-koppeltabel'))
      expect(teksten).toHaveLength(1)
      for (const tekst of teksten) expect(teLang(tekst)).toEqual([])
      act(() => root.unmount())
      container.remove()
      root = container = undefined
    }
  })

  it('de bronregel, de terugval en de noot van het ROA-oordeel per sector (#1541)', async () => {
    const roa = ARBEIDSMARKT_MBO.roa_per_sector
    for (const terugval of [null, 'provincie', 'landelijk']) {
      const regio = { ...roa, terugval, ...(terugval === 'provincie' && { regio: 'provincie Overijssel', regiotype: 'provincie' }) }
      await renderIn(createElement(RoaSectorSection, { data: { roa_per_sector: regio } }))
      const teksten = tekstenVan(container.querySelectorAll('.db-roa-bron, .db-roa-terugval, .db-noot'))
      expect(teksten.length).toBeGreaterThan(1)
      for (const tekst of teksten) expect(teLang(tekst)).toEqual([])
      act(() => root.unmount())
      container.remove()
      root = container = undefined
    }
  })

  it('de ondertitel van "Gediplomeerden en vacatures per sector"', async () => {
    payloads['/api/dashboard/arbeidsmarktmatch'] = { ...dashboards.arbeidsmarktmatch, aanbod_vraag_duiding: AANBOD_VRAAG_DUIDING }
    payloads['/api/dashboard/regio'] = dashboards.regio
    await renderIn(createElement(InlineDashboardArbeidsmarkt, { instelling: dashboards.arbeidsmarktmatch.instelling }))

    const ondertitel = tekstenVan(container.querySelectorAll('.chart-sub, .db-sectie-sub'))
      .find(s => s.startsWith('Gemiddeld aantal gediplomeerden'))
    expect(ondertitel).toContain('diplomajaren 2023 tot en met 2025')
    expect(teLang(ondertitel)).toEqual([])
  })

  it('de uitleg in "Mijn gegevens verwijderen"', async () => {
    await renderIn(createElement(MijnGegevensVerwijderen, { onVerwijderd: vi.fn() }))
    const knop = document.querySelector('.mijn-gegevens-verwijderen-btn')
    await act(async () => { knop.click() })
    const dialoog = document.querySelector('[role="alertdialog"]')
    const teksten = tekstenVan(document.getElementById(dialoog.getAttribute('aria-describedby')).querySelectorAll('p'))
    expect(teksten.join(' ')).toContain('al je feedback')
    for (const tekst of teksten) expect(teLang(tekst)).toEqual([])
  })
})
