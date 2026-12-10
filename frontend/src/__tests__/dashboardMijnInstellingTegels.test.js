// @vitest-environment jsdom
// Bundel F1 (#1552): Mijn instelling toont elk kerncijfer één keer, met de verandering ten opzichte van vorig jaar in de
// Kerncijfers (#1509); "ten minste" staat op elke overgebleven tegel met een onderdrukte cel (#1510); het hbo/wo-blok
// zonder rendement wijst naar het dashboard Opleidingen (#1511); de cohorttabel zegt dat de diploma's die van de hele
// instelling in dat jaar zijn (#1542).
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import dashboards from './fixtures/dashboards.json'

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

import { InlineDashboardMijnInstelling } from '../components/dashboards/mijn-instelling/index'
import { RendementSection, CohortenTable } from '../components/dashboards/mijn-instelling/rendement-section'
import { BronnenAan } from '../bronnenAan'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }

const HBO = dashboards.regio
const PERIODEN = HBO.perioden

// Een mbo-instelling met cohorten: de oude tegel "Instroom 2025/26" herhaalde daar de Eerstejaars.
const MBO = {
  ...HBO,
  type: 'mbo',
  instelling: 'ROC Midden Nederland',
  geslacht: undefined,
  geslacht_trend: undefined,
  benchmark: { ...HBO.benchmark, soort: 'mbo', populatie: 'mbo-instellingen in provincie Utrecht' },
}
const MBO_RENDEMENT = {
  instelling: 'ROC Midden Nederland', gevonden: true, type: 'mbo', perioden: PERIODEN,
  definitie: { naam: "Diploma's na 3 jaar per eerstejaars", termijn: 3, definitie: 'x' },
  rendement_per_jaar: { 2021: 0.6, 2022: 0.62 },
  weggelaten: {}, peers_weggelaten: {},
  // Alleen 4.505 (cohort 2021/22, 4 jaar later) is het getal uit de issue; de rest is illustratief.
  pseudo_cohorten: [
    { instroom_jaar: 2021, instroom: 6386, gediplomeerden_t3: 3900, gediplomeerden_t4: 4505, gediplomeerden_t5: null },
    { instroom_jaar: 2022, instroom: 6386, gediplomeerden_t3: 3960, gediplomeerden_t4: null, gediplomeerden_t5: null },
  ],
}

let root
let container

afterEach(() => {
  act(() => root?.unmount())
  container?.remove()
  root = container = undefined
  for (const k of Object.keys(payloads)) delete payloads[k]
})

async function renderIn(element, bronnen = {}) {
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(createElement(BronnenAan.Provider, { value: bronnen }, element)) })
  await act(async () => { await new Promise(r => setTimeout(r, 0)) })
  return container
}

async function dashboard(regio, rendement) {
  payloads['/api/dashboard/regio'] = regio
  if (rendement) payloads['/api/dashboard/rendement'] = rendement
  return renderIn(createElement(InlineDashboardMijnInstelling, { instelling: regio.instelling }))
}

const tegels = () => [...container.querySelectorAll('.kpi-card')].map(k => ({
  label: k.querySelector('.kpi-label')?.textContent ?? '',
  waarde: k.querySelector('.kpi-value')?.textContent ?? '',
  tekst: k.textContent,
}))
const tegel = begin => tegels().filter(t => t.label.startsWith(begin))

describe('elk kerncijfer één keer als tegel (#1509)', () => {
  it.each([['hbo', HBO, undefined], ['mbo', MBO, MBO_RENDEMENT]])('%s: geen twee tegels met hetzelfde label en dezelfde waarde', async (_n, regio, rendement) => {
    await dashboard(regio, rendement)
    const sleutels = tegels().map(t => `${t.label}|${t.waarde}`)
    expect(new Set(sleutels).size).toBe(sleutels.length)
    for (const begin of ['Ingeschrevenen', 'Eerstejaars', 'Gediplomeerden']) expect(tegel(begin)).toHaveLength(1)
    // De mbo-tegel "Instroom <cohort>" herhaalde de Eerstejaars.
    expect(tegel('Instroom')).toHaveLength(0)
    expect(container.textContent).not.toContain('eerstejaars in cohort')
  })

  it('de tegels in de Kerncijfers tonen de verandering ten opzichte van vorig jaar', async () => {
    await dashboard(HBO)
    // 35.058 - 35.780, 6.386 - 6.548, 6.438 - 5.854
    expect(tegel('Ingeschrevenen')[0].tekst).toContain('↓ 722 ten opzichte van vorig jaar')
    expect(tegel('Eerstejaars')[0].tekst).toContain('↓ 162 ten opzichte van vorig jaar')
    expect(tegel('Gediplomeerden')[0].tekst).toContain('↑ 584 ten opzichte van vorig jaar')
    const trend = [...container.querySelectorAll('.kpi-trend.up, .kpi-trend.down')].map(e => e.className)
    expect(trend).toEqual(['kpi-trend down', 'kpi-trend down', 'kpi-trend up'])
  })

  it('de overige sectietegels blijven, en elke noot staat één keer', async () => {
    await dashboard(HBO)
    expect(tegel('Regiototaal')).toHaveLength(1)
    expect(tegel('Geslachtsverhouding')).toHaveLength(1)
    expect(tegel("Diploma's per 100 ingeschrevenen")).toHaveLength(1)
    // De fixture loopt bij de diploma's een jaar achter: de diplomanoot staat er, één keer.
    expect(container.querySelectorAll('[data-testid="diplomanoot"]')).toHaveLength(1)
  })

  it('de eerstejaarsnoot staat één keer', async () => {
    await dashboard({ ...MBO, eerstejaars: { 2023: 11000, 2024: 11602 } })
    expect(container.querySelectorAll('[data-testid="jaarnoot"]')).toHaveLength(1)
  })

  it('laat geen lege tegelrij staan', async () => {
    await dashboard({ ...MBO, benchmark: { ...MBO.benchmark, totaal_regio: undefined } }, MBO_RENDEMENT)
    for (const grid of container.querySelectorAll('.kpi-grid')) expect(grid.children.length).toBeGreaterThan(0)
  })
})

describe('"ten minste" op elke tegel met een onderdrukte cel (#1510)', () => {
  it('Kerncijfers en Regiototaal zeggen "ten minste" bij een lege cel in dat jaar', async () => {
    await dashboard({ ...HBO, onderdrukt: { ingeschrevenen: { 2025: 1 }, eerstejaars: { 2025: 2 }, gediplomeerden: { 2024: 1 } } })
    for (const begin of ['Ingeschrevenen', 'Eerstejaars', 'Gediplomeerden', 'Regiototaal']) {
      expect(tegel(begin)[0].waarde).toMatch(/^ten minste/)
    }
    // Geen tegel toont een van die getallen zonder "ten minste".
    for (const getal of ['35.058', '6.386', '6.438']) {
      for (const t of tegels().filter(t => t.waarde.includes(getal))) expect(t.waarde).toContain('ten minste')
    }
  })

  it('zonder onderdrukte cel zegt geen tegel "ten minste"', async () => {
    await dashboard(HBO)
    expect(container.querySelectorAll('.kpi-card .kpi-ondergrens')).toHaveLength(0)
    for (const t of tegels()) expect(t.tekst).not.toContain('ten minste')
  })
})

describe('het hbo/wo-blok wijst naar het dashboard Opleidingen (#1511)', () => {
  const GEEN = dashboards.rendement
  const link = () => container.querySelector('a[href^="/dashboards?id=__builtin_opleidingen__"]')

  it.each(['Hogeschool Utrecht', 'Universiteit Utrecht'])('%s: met de Studiekeuzedatabase een link met de instelling', async instelling => {
    await renderIn(createElement(RendementSection, { data: { ...GEEN, instelling }, instelling, dark: false }), { studiekeuze: true })
    expect(link().getAttribute('href')).toBe(`/dashboards?id=__builtin_opleidingen__&instelling=${encodeURIComponent(instelling)}`)
    const zin = link().closest('p').textContent
    expect(zin).toContain('Dat komt uit de Studiekeuzedatabase (LCSK) en is een andere maat')
    expect(zin).toContain('per opleiding, niet per instelling')
    // De reden van de server blijft staan, ongewijzigd.
    expect(container.textContent).toContain(GEEN.geen_rendement)
  })

  it('zonder de sleutel van de Studiekeuzedatabase geen link', async () => {
    await renderIn(createElement(RendementSection, { data: GEEN, instelling: 'Hogeschool Utrecht', dark: false }), {})
    expect(link()).toBeNull()
    expect(container.textContent).toContain(GEEN.geen_rendement)
  })

  it('bij het mbo geen link', async () => {
    await renderIn(createElement(RendementSection, { data: MBO_RENDEMENT, instelling: 'ROC Midden Nederland', dark: false }), { studiekeuze: true })
    expect(link()).toBeNull()
  })
})

describe('de kolomkoppen van de cohorttabel (#1542)', () => {
  const tabel = () => renderIn(createElement(CohortenTable, { data: MBO_RENDEMENT, dark: false }))
  const koppen = () => [...container.querySelectorAll('thead th')].map(th => th.textContent)

  it('zegt "jaar later" en "alle diploma\'s van de instelling", niet "Diploma\'s na"', async () => {
    await tabel()
    for (const kop of koppen()) expect(kop.startsWith("Diploma's na")).toBe(false)
    expect(koppen()[2]).toContain("Alle diploma's van de instelling")
    // Een groepskop boven de drie termijnen, zodat een schermlezer hem bij elk getal noemt.
    expect(container.querySelectorAll('thead th')[2].getAttribute('scope')).toBe('colgroup')
    const alles = koppen().join(' | ')
    for (const n of [3, 4, 5]) expect(alles).toContain(`${n} jaar later`)
  })

  it('toont onder een getal klein het diplomajaar; een ontbrekend jaar blijft "—"', async () => {
    await tabel()
    const rij = [...container.querySelectorAll('tbody tr')].find(tr => tr.cells[0].textContent === '2021/22')
    const vier = rij.cells[3]
    expect(vier.textContent).toBe('4.505in 2025')
    expect(vier.querySelector('.cohort-diplomajaar').textContent).toBe('in 2025')
    const vijf = rij.cells[4]
    expect(vijf.textContent).toBe('—')
    expect(vijf.querySelector('.cohort-diplomajaar')).toBeNull()
  })

  it('ondertitel en caption zeggen dat de diploma\'s niet alleen van dit cohort zijn', async () => {
    await tabel()
    const ondertitel = "Per cohort de eerstejaars, en alle mbo-diploma's van de instelling in het jaar 3, 4 en 5 jaar later. Die diploma's zijn niet alleen van dit cohort: een later jaar kan lager zijn, en hetzelfde diplomajaar staat bij meer cohorten."
    expect(container.querySelector('.chart-sub').textContent).toBe(ondertitel)
    expect(container.querySelector('caption').textContent).toContain('niet alleen van dit cohort')
  })
})
