// @vitest-environment jsdom
// Vaste teksten die elke gebruiker ziet, houden zich aan B1: geen zin boven 25 woorden (#1139, #1426, #1578). Elke regel
// is een eigen blok (een alinea of een opsommingspunt, zonder het `-` ervoor); daarbinnen eindigt een zin op `.`, `!`,
// `?`, `;` of `:` gevolgd door een hoofdletter. Woorden tellen als stukken tussen witruimte. Dezelfde splitsing staat in
// tests/test_zinslengte_vaste_teksten.py voor de teksten uit de backend.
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
import DataExport, { CSV_UITLEG } from '../components/DataExport'
import { metGeavanceerd } from './helpers/geavanceerd'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }

const MAX_WOORDEN = 25
const ZINSGRENS = /(?<=[.!?;:])\s+(?=[A-ZÀ-ÖØ-Þ])/u
const OPSOMMINGSTEKEN = /^\s*(?:[-*•]|\d{1,2}[.)])\s+/u

function zinnen(tekst) {
  return tekst.trim().split('\n')
    .map(regel => regel.replace(OPSOMMINGSTEKEN, '').trim())
    .filter(Boolean)
    .flatMap(regel => regel.split(ZINSGRENS))
    .filter(Boolean)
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

  it('de splitsing telt elke regel en elk opsommingspunt apart', () => {
    expect(zinnen('Vragen die wel kunnen:\n- Hoeveel? Echt!\n- Welke?\n\nKlaar.'))
      .toEqual(['Vragen die wel kunnen:', 'Hoeveel?', 'Echt!', 'Welke?', 'Klaar.'])
  })

  it('de uitleg "Wat staat er in de CSV?" onder een antwoord, met Geavanceerd (#1578)', async () => {
    expect(teLang(CSV_UITLEG)).toEqual([])
    const tools = [{ name: 'query_data', label: 'Data gefilterd', done: true, exportKey: 'duo:x:0:ab' }]
    await renderIn(metGeavanceerd(createElement(DataExport, { tools, settled: true })))
    const teksten = tekstenVan(container.querySelectorAll('.data-export-uitleg p'))
    expect(teksten).toEqual([CSV_UITLEG])
    for (const tekst of teksten) expect(teLang(tekst)).toEqual([])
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
