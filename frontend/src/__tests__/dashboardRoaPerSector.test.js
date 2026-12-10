// @vitest-environment jsdom
// #1541: het dashboard Arbeidsmarkt leidt zelf geen oordeel per sector meer af (schaarste, evenwicht, overaanbod uit
// vacature- en diploma-aandelen). Bovenaan staat het oordeel van ROA per opleidingssector: de ITA-typering 2030 in de
// arbeidsmarktregio van de instelling (terugval: provincie, dan Nederland) en landelijk, als woord in de kleur van haar
// oordeel, met de bronregel en de noot dat het een oordeel per sector is, niet per instelling. Tot #1541 testte dit
// bestand (dashboardMatchDuiding) de duiding van de labels.
import { describe, it, expect, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import dashboards from './fixtures/dashboards.json'
import { ARBEIDSMARKT_MBO } from './fixtures/arbeidsmarktMbo'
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

import { InlineDashboardArbeidsmarkt } from '../components/dashboards'
import { RoaSectorSection, roaTerugvalTekst } from '../components/dashboards/shared/charts-arbeidsmarkt'
import { oordeelKleur } from '../components/dashboards/shared/chart-opts'
import { jarenTekst } from '../components/dashboards/shared/vacatures'

globalThis.IS_REACT_ACT_ENVIRONMENT = true
globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} }

const TITEL = 'Arbeidsmarktperspectief tot 2030 per sector (ROA)'
const OORDEELWOORDEN = ['Schaarste', 'Evenwicht', 'Overaanbod', 'Aansluiting per sector', 'drempel']

let root
let container

afterEach(() => {
  act(() => root?.unmount())
  container?.remove()
  root = container = undefined
  for (const k of Object.keys(payloads)) delete payloads[k]
})

async function renderIn(element, { dark = false } = {}) {
  window.matchMedia = q => ({ matches: dark && q.includes('dark'), media: q, addEventListener() {}, removeEventListener() {} })
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => { root.render(element) })
  await act(async () => { await new Promise(r => setTimeout(r, 0)) })
}

async function arbeidsmarkt(lading) {
  payloads['/api/dashboard/arbeidsmarktmatch'] = { ...lading, aanbod_vraag_duiding: AANBOD_VRAAG_DUIDING }
  payloads['/api/dashboard/regio'] = dashboards.regio
  await renderIn(createElement(InlineDashboardArbeidsmarkt, { instelling: lading.instelling }))
}

const tabel = () => container.querySelector('table.db-roa-sector')
const rij = naam => [...tabel().querySelectorAll('tbody tr')].find(tr => tr.querySelector('th')?.textContent === naam)
const cellen = naam => [...rij(naam).querySelectorAll('td')]

describe('jaren in woorden', () => {
  it('noemt de diplomajaren als bereik', () => {
    expect(jarenTekst([2023, 2024, 2025])).toBe('2023 tot en met 2025')
    expect(jarenTekst([2025])).toBe('2025')
    expect(jarenTekst([])).toBeNull()
  })
})

describe('het oordeel van ROA per opleidingssector staat bovenaan (#1541)', () => {
  it('mbo: ROC van Twente krijgt de typering van Twente en Nederland, als woord met kleur', async () => {
    await arbeidsmarkt(ARBEIDSMARKT_MBO)

    expect(container.querySelector('.db-sectiekop h2').textContent).toBe(TITEL)
    const koppen = [...tabel().querySelectorAll('thead th')].map(th => th.textContent)
    expect(koppen).toEqual(['Opleidingssector', 'Twente', 'Nederland'])
    expect(cellen('Mbo4 - techniek, bouw en procesindustrie').map(td => td.textContent)).toEqual(['goed', 'goed'])
    expect(cellen('Mbo4 - handel, ondernemerschap, transport en logistiek').map(td => td.textContent)).toEqual(['matig', 'redelijk'])
    // Het woord staat er, de kleur is een extra uit oordeelKleur (4,5:1 als tekst, #905).
    const [twente, nederland] = cellen('Mbo4 - handel, ondernemerschap, transport en logistiek').map(td => td.querySelector('span'))
    expect(twente.style.color).toBe(rgb(oordeelKleur('matig', false)))
    expect(nederland.style.color).toBe(rgb(oordeelKleur('gemiddeld', false)))
  })

  it('mbo: alleen niveaus en rijen waarvoor ROA in de regio een typering geeft, subsectoren onder hun sector', async () => {
    await arbeidsmarkt(ARBEIDSMARKT_MBO)

    const niveaus = [...tabel().querySelectorAll('tr.db-roa-niveau th')].map(th => th.textContent)
    expect(niveaus).toEqual(['Mbo2', 'Mbo3', 'Mbo4'])
    expect(rij('Mbo4 - techniek, bouw en procesindustrie').className).toBe('db-roa-subsector')
    expect(rij('Mbo4 - techniek en ict').className).toBe('db-roa-sectorrij')
    const namen = [...tabel().querySelectorAll('tbody tr th[scope="row"]')].map(th => th.textContent)
    expect(namen).toHaveLength(ARBEIDSMARKT_MBO.roa_per_sector.rijen.length)
  })

  it('hbo: Hogeschool Utrecht krijgt bachelor- en mastersectoren van Midden-Utrecht', async () => {
    await arbeidsmarkt(dashboards.arbeidsmarktmatch)

    const niveaus = [...tabel().querySelectorAll('tr.db-roa-niveau th')].map(th => th.textContent)
    expect(niveaus).toEqual(['Bachelor', 'Master, doctor'])
    expect([...tabel().querySelectorAll('thead th')].map(th => th.textContent)).toEqual(['Opleidingssector', 'Midden-Utrecht', 'Nederland'])
    expect(container.textContent).not.toMatch(/Mbo\d - /)
  })

  it('de bronregel noemt ROA AIS tot 2030, de editie en de regio, en de noot zegt: per sector, niet per instelling', async () => {
    await arbeidsmarkt(ARBEIDSMARKT_MBO)

    expect(container.querySelector('.db-roa-bron').textContent).toBe('Bron: ROA AIS tot 2030, editie 2026; regio: arbeidsmarktregio Twente en Nederland.')
    expect(container.textContent).toContain('oordeel van ROA per opleidingssector, niet per instelling')
    expect(container.querySelector('.db-roa-terugval')).toBeNull()
  })

  it.each([
    ['mbo', ARBEIDSMARKT_MBO],
    ['hbo', dashboards.arbeidsmarktmatch],
  ])('%s: het dashboard zegt geen schaarste, evenwicht, overaanbod, aansluiting of drempel', async (_niveau, lading) => {
    await arbeidsmarkt(lading)

    for (const woord of OORDEELWOORDEN) expect(container.textContent).not.toContain(woord)
    expect(container.textContent).not.toMatch(/schaarste|overaanbod/i)
  })
})

describe('de terugval staat erbij (#1541)', () => {
  const roa = ARBEIDSMARKT_MBO.roa_per_sector

  it('een regio zonder ROA-cijfer: de provincie, en het dashboard zegt waarom', async () => {
    const provincie = { ...roa, regio: 'provincie Overijssel', regiotype: 'provincie', terugval: 'provincie' }
    await arbeidsmarkt({ ...ARBEIDSMARKT_MBO, roa_per_sector: provincie })

    expect(container.querySelector('.db-roa-terugval').textContent).toBe(
      'ROA geeft geen typering per sector voor de arbeidsmarktregio Twente; de tabel toont daarom de provincie Overijssel.',
    )
    expect([...tabel().querySelectorAll('thead th')].map(th => th.textContent)).toEqual(['Opleidingssector', 'provincie Overijssel', 'Nederland'])
    expect(container.querySelector('.db-roa-bron').textContent).toContain('regio: provincie Overijssel en Nederland')
  })

  it('zonder regio en provincie: alleen Nederland, één kolom', async () => {
    const landelijk = { ...roa, regio: 'Nederland', regiotype: 'landelijk', terugval: 'landelijk' }
    await arbeidsmarkt({ ...ARBEIDSMARKT_MBO, roa_per_sector: landelijk })

    expect(container.querySelector('.db-roa-terugval').textContent).toBe(
      'ROA geeft geen typering per sector voor de arbeidsmarktregio Twente, en ook niet voor de provincie; de tabel toont daarom alleen Nederland.',
    )
    expect([...tabel().querySelectorAll('thead th')].map(th => th.textContent)).toEqual(['Opleidingssector', 'Nederland'])
  })

  it('een instelling zonder bekende arbeidsmarktregio', () => {
    expect(roaTerugvalTekst({ ...roa, arbeidsmarktregio: null, regio: 'provincie Overijssel', regiotype: 'provincie', terugval: 'provincie' }))
      .toBe('De arbeidsmarktregio van deze instelling is onbekend; de tabel toont daarom de provincie Overijssel.')
    expect(roaTerugvalTekst(roa)).toBeNull()
  })

  it('zonder rijen (ROA laadde niet) tekent de sectie niets', async () => {
    await renderIn(createElement(RoaSectorSection, { data: { roa_per_sector: null } }))
    expect(container.textContent).toBe('')
  })
})

// "#DD784B" → "rgb(221, 120, 75)": jsdom geeft een kleur in style terug als rgb().
function rgb(hex) {
  const n = parseInt(hex.slice(1), 16)
  return `rgb(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255})`
}
