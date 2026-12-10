// @vitest-environment jsdom
// #1535: een tabel uit het chatantwoord mag mee naar het rapport, als de gebruiker het kiest. De dialoog toont per beurt
// elke tabel met een vinkje, zoals een figuur: standaard aan bij Uitgebreid, uit bij Kort (#997). Het rapport toont een
// gekozen tabel met dezelfde rijen, kolommen en getallen als in de chat; Word en Markdown ook.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import axe from 'axe-core'
import OnderzoeksvraagDialoog from '../components/OnderzoeksvraagDialoog'
import { GEEN_KEUZE, MAX_TABELLEN, aanTabellen, metKeuze, wisselBeurt, wisselTabel } from '../rapportKeuze'
import { KORT, UITGEBREID } from '../rapportvorm'
import { buildReportHtml } from '../reportHtml'
import { rapportUitHtml } from '../rapportUitHtml'
import { rapportMarkdown } from '../rapportMarkdown'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const VOORSTEL = 'Hoe ontwikkelt de instroom zich?'
const ITEMS = [
  {
    beurt: 1, vraag: 'Instroom Radboud', bronnen: ['DUO — Ingeschrevenen'], bouwt_voort_op: [],
    figuren: [{ id: 'f1', titel: 'Instroom' }],
    tabellen: [{ id: 't1-1-a', kop: 'Studiejaar · Eerstejaars · Ingeschreven' }],
  },
  {
    beurt: 2, vraag: 'Rendement', bronnen: ['CBS — Rendement'], bouwt_voort_op: [],
    tabellen: [{ id: 't2-1-b', kop: 'Jaar · Rendement' }, { id: 't2-2-c', kop: 'Jaar · Aantal' }],
  },
]
const KLAAR = { status: 'klaar', items: ITEMS }

let root
let container
let onGenereer

async function toon({ functie, checklist = KLAAR } = {}) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => {
    root.render(createElement(OnderzoeksvraagDialoog, {
      voorstel: VOORSTEL, max: 4000, checklist, functie, onGenereer, onClose: () => {},
    }))
  })
}

beforeEach(() => {
  onGenereer = vi.fn()
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
})

afterEach(async () => {
  if (root) await act(async () => root.unmount())
  container?.remove()
  root = null
  delete window.matchMedia
})

const tabelvakjes = () => [...container.querySelectorAll('.rapport-keuze-tabellen input[type="checkbox"]')]
const vraagvakjes = () => [...container.querySelectorAll('.rapport-keuze-lijst > li > label > input[type="checkbox"]')]
const genereer = () => [...container.querySelectorAll('button')].find(b => b.textContent === 'Maak')
const vormKnop = vorm => container.querySelector(`input[type="radio"][value="${vorm}"]`)
const klik = el => act(async () => { el.click() })
const samenvatting = () => container.querySelector('summary').textContent

describe('de tabellen in de dialoog', () => {
  it('toont per beurt elke tabel met een vinkje en de kop als naam; de samenvatting telt ze', async () => {
    await toon()

    expect(tabelvakjes().map(v => v.labels[0].textContent)).toEqual([
      'Tabel: Studiejaar · Eerstejaars · Ingeschreven', 'Tabel: Jaar · Rendement', 'Tabel: Jaar · Aantal',
    ])
    expect(samenvatting()).toBe('Vragen in het rapport: 2 van 2 · figuren: 1 van 1 · tabellen: 3 van 3')
    expect(container.textContent)
      .toContain('Het rapport toont alleen de aangevinkte figuren en tabellen uit het gesprek en tekent er zelf geen.')
    expect((await axe.run(container, { rules: { region: { enabled: false } } })).violations).toEqual([])
  })

  it('Uitgebreid: standaard aan, en Maak stuurt de ids', async () => {
    await toon({ functie: 'Onderzoeker' })

    expect(tabelvakjes().every(v => v.checked)).toBe(true)
    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, {
      vorm: UITGEBREID, beurten: [1, 2], figuren: ['f1'], tabellen: ['t1-1-a', 't2-1-b', 't2-2-c'],
    })
  })

  it('Kort: standaard uit', async () => {
    await toon({ functie: 'Bestuurder' })

    expect(tabelvakjes().some(v => v.checked)).toBe(false)
    expect(samenvatting()).toContain('tabellen: 0 van 3')
    await klik(genereer())
    expect(onGenereer.mock.calls[0][1]).toMatchObject({ vorm: KORT, tabellen: [] })
  })

  it('wisselen van vorm zet de standaard; een tabel die de gebruiker zelf koos, houdt die keuze', async () => {
    await toon({ functie: 'Bestuurder' })
    await klik(tabelvakjes()[1]) // aan, met de hand

    await klik(vormKnop(UITGEBREID))
    expect(tabelvakjes().map(v => v.checked)).toEqual([true, true, true])
    await klik(tabelvakjes()[2]) // uit, met de hand
    await klik(vormKnop(KORT))
    expect(tabelvakjes().map(v => v.checked)).toEqual([false, true, false])
    await klik(vormKnop(UITGEBREID))
    expect(tabelvakjes().map(v => v.checked)).toEqual([true, true, false])
  })

  it('een beurt uit zet haar tabellen uit; een tabel aan zet haar beurt aan', async () => {
    await toon()
    await klik(vraagvakjes()[1])

    expect(tabelvakjes().map(v => v.checked)).toEqual([true, false, false])
    await klik(tabelvakjes()[2])
    expect(vraagvakjes()[1].checked).toBe(true)
    await klik(genereer())
    expect(onGenereer.mock.calls[0][1]).toMatchObject({ beurten: [1, 2], tabellen: ['t1-1-a', 't2-2-c'] })
  })

  it(`meer dan ${MAX_TABELLEN} tabellen aan kan niet worden verstuurd, en de melding zegt waarom`, async () => {
    const veel = { status: 'klaar', items: [{ ...ITEMS[0], tabellen: [1, 2, 3, 4, 5].map(i => ({ id: `t${i}`, kop: `K${i}` })) }] }
    await toon({ checklist: veel })

    await klik(genereer())
    expect(onGenereer).not.toHaveBeenCalled()
    expect(container.querySelector('[role="alert"]').textContent)
      .toBe(`Kies hoogstens ${MAX_TABELLEN} tabellen voor het rapport. Nu staan er 5 aan: zet er tabellen uit in de lijst.`)
  })

  it('zonder tabellen in het gesprek gaat er geen tabelveld mee', async () => {
    await toon({ checklist: { status: 'klaar', items: ITEMS.map(({ tabellen: _weg, ...rest }) => rest) } })

    await klik(genereer())
    expect(onGenereer.mock.calls[0][1]).not.toHaveProperty('tabellen')
    expect(samenvatting()).not.toContain('tabellen')
  })
})

describe('de keuze in rapportKeuze.js', () => {
  it('één beurt met alleen een tabel is een keuze waard', () => {
    expect(metKeuze({ status: 'klaar', items: [{ beurt: 1, tabellen: [{ id: 't', kop: 'K' }] }] })).toBe(true)
  })

  it('een beurt weer aan zet haar tabellen terug op de standaard van de vorm', () => {
    const uit = wisselTabel(GEEN_KEUZE, ITEMS[1], 't2-1-b', false)
    const weer = wisselBeurt(wisselBeurt(uit, ITEMS[1], false, ITEMS), ITEMS[1], true, ITEMS)
    expect(aanTabellen(ITEMS, weer, UITGEBREID)).toEqual(['t1-1-a', 't2-1-b', 't2-2-c'])
    expect(aanTabellen(ITEMS, weer, KORT)).toEqual([])
  })
})

// ── Het rapport ──────────────────────────────────────────────────────────

const TABEL = {
  titel: 'Ontwikkeling',
  toelichting: 'Het totaal daalde met 4,3%.',
  bron: 'DUO — Ingeschrevenen hoger onderwijs (p01hoinges)',
  kop: ['Studiejaar', 'Eerstejaars', 'Ingeschreven'],
  rijen: [
    ['2021/22', '3.163', '24.134'],
    ['2023/24', '≥ 3.410', '23.800'],
    ['2024/25', 'ten minste 3.147', '23.450'],
    ['2025/26', '<b>2.977</b>', '23.091'],
  ],
}
const SPEC = {
  title: 'Instroom', onderzoeksvraag: 'Hoe ontwikkelt de instroom zich?', beantwoordt: ['De instroom'],
  definities: [{ begrip: 'Eerstejaars', definitie: 'Voor het eerst ingeschreven.' }],
  conclusie: 'De instroom daalde.', bronnen: ['DUO'], tabellen: [TABEL],
}
const doc = html => new window.DOMParser().parseFromString(html, 'text/html')

describe('de tabel in het rapport', () => {
  it.each([KORT, UITGEBREID])('%s: dezelfde rijen, kolommen en getallen als in de chat, ook "≥" en "ten minste"', vorm => {
    const d = doc(buildReportHtml({ ...SPEC, vorm }))
    const tab = d.querySelector('.tab')
    const cellen = [...tab.querySelectorAll('tr')].map(tr => [...tr.children].map(c => c.textContent))

    expect(cellen).toEqual([TABEL.kop, ...TABEL.rijen])
    // Tekst uit de chat blijft tekst: geen opmaak of tag van het model.
    expect(tab.querySelector('td b')).toBeNull()
    expect(tab.querySelector('.tab-title').textContent).toBe('Ontwikkeling')
    expect(tab.querySelector('.tab-bron').textContent).toBe(`Bron: ${TABEL.bron}`)
    expect(tab.querySelector('.tab-note').textContent).toBe(TABEL.toelichting)
  })

  it('Kort zet de tabellen na de figuren en vóór de reikwijdte; Uitgebreid na de figuren en vóór de conclusie', () => {
    const kopjes = vorm => [...doc(buildReportHtml({ ...SPEC, vorm })).querySelectorAll('.body h2.section-label')].map(h => h.textContent)

    expect(kopjes(KORT)).toEqual(['Onderzoeksvraag', 'Conclusie', 'Tabellen', 'Reikwijdte', 'Gekozen definities', 'Bronnen'])
    expect(kopjes(UITGEBREID)).toEqual(['Onderzoeksvraag', 'Reikwijdte', 'Gekozen definities', 'Tabellen', 'Conclusie', 'Bronnen'])
  })

  it('een rapport zonder tabellen heeft geen sectie Tabellen', () => {
    expect(buildReportHtml({ ...SPEC, tabellen: undefined })).not.toContain('Tabellen')
  })

  it('Markdown toont de tabel met dezelfde cellen', () => {
    const md = rapportMarkdown(rapportUitHtml(buildReportHtml({ ...SPEC, vorm: KORT })))

    expect(md).toContain([
      '## Tabellen', '', '### Ontwikkeling', '',
      '| Studiejaar | Eerstejaars | Ingeschreven |', '|---|---|---|',
      '| 2021/22 | 3.163 | 24.134 |', '| 2023/24 | ≥ 3.410 | 23.800 |', '| 2024/25 | ten minste 3.147 | 23.450 |',
      '| 2025/26 | <b>2.977</b> | 23.091 |', '', `Bron: ${TABEL.bron}`, '', TABEL.toelichting,
    ].join('\n'))
  })
})
