// @vitest-environment jsdom
// #997: de rapportvorm, Kort of Uitgebreid. De functie uit het profiel vult de keuze in de dialoog alleen vooraf in
// (Bestuurder en Directeur: Kort); een andere keuze geldt voor dat ene rapport. De vorm bepaalt in code de volgorde van
// de secties; wat tegen een verkeerde conclusie beschermt, staat in beide vormen.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import axe from 'axe-core'
import OnderzoeksvraagDialoog from '../components/OnderzoeksvraagDialoog'
import { FUNCTIES } from '../functies'
import { KORT, UITGEBREID, VOLGORDE, standaardVorm } from '../rapportvorm'
import { buildReportHtml, manifestHtml } from '../reportHtml'
import { rapportUitHtml } from '../rapportUitHtml'
import { rapportMarkdown } from '../rapportMarkdown'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const fixture = naam => readFileSync(join(__dirname, '..', '..', '..', 'tests', 'fixtures', 'rapport_docx', naam), 'utf-8')

// ── De standaard per functie ──────────────────────────────────────────────

describe('de beginkeuze uit de functie', () => {
  it.each(FUNCTIES.map(f => [f, ['Bestuurder', 'Directeur'].includes(f) ? KORT : UITGEBREID]))(
    '%s geeft %s', (functie, vorm) => {
      expect(standaardVorm(functie)).toBe(vorm)
    })

  it.each([undefined, null, '', 'bestuurder', 'Rector'])('zonder bekende functie (%s): Uitgebreid', functie => {
    expect(standaardVorm(functie)).toBe(UITGEBREID)
  })
})

// ── De dialoog ────────────────────────────────────────────────────────────

const VOORSTEL = 'Hoe ontwikkelt de instroom zich?'
const ITEMS = [
  {
    beurt: 1, vraag: 'Instroom Radboud', bronnen: ['DUO — Ingeschrevenen'], bouwt_voort_op: [],
    figuren: [{ id: 'a', titel: 'Instroom' }, { id: 'b', titel: 'Totaal' }, { id: 'c', titel: 'Marktaandeel' }],
  },
  { beurt: 2, vraag: 'Internationaal', bronnen: ['CBS — Internationaal'], bouwt_voort_op: [], figuren: [{ id: 'd', titel: 'Internationaal' }] },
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

async function sluit() {
  if (root) await act(async () => root.unmount())
  container?.remove()
  root = null
}

beforeEach(() => {
  onGenereer = vi.fn()
  window.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })
})

afterEach(async () => {
  await sluit()
  delete window.matchMedia
})

const vormen = () => [...container.querySelectorAll('input[type="radio"]')]
const gekozenVorm = () => vormen().find(r => r.checked)?.value
const figuurvakjes = () => [...container.querySelectorAll('.rapport-keuze-figuren input[type="checkbox"]')]
const genereer = () => [...container.querySelectorAll('button')].find(b => b.textContent === 'Maak')
const klik = el => act(async () => { el.click() })
const vormKnop = vorm => vormen().find(r => r.value === vorm)

describe('de keuze Vorm in de dialoog', () => {
  it('heeft Kort en Uitgebreid als keuzerondjes in een fieldset met een zichtbare legend', async () => {
    await toon()

    const set = container.querySelector('fieldset.rapport-vorm')
    expect(set.querySelector('legend').textContent).toBe('Vorm van het rapport')
    expect(vormen().map(r => r.labels[0].querySelector('.rapport-vorm-naam').textContent)).toEqual(['Kort', 'Uitgebreid'])
    // Elk rondje zegt wat de vorm doet.
    for (const r of vormen()) expect(document.getElementById(r.getAttribute('aria-describedby')).textContent).not.toBe('')
    expect((await axe.run(container, { rules: { region: { enabled: false } } })).violations).toEqual([])
  })

  it.each(FUNCTIES.map(f => [f, standaardVorm(f)]))('staat bij functie %s op %s, en Maak stuurt die vorm', async (functie, vorm) => {
    await toon({ functie })

    expect(gekozenVorm()).toBe(vorm)
    await klik(genereer())
    expect(onGenereer.mock.calls[0][1].vorm).toBe(vorm)
  })

  it('staat zonder functie op Uitgebreid, ook zonder checklist', async () => {
    await toon({ checklist: { status: 'klaar', items: [] } })

    expect(gekozenVorm()).toBe(UITGEBREID)
    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: UITGEBREID })
  })

  it('een andere keuze geldt alleen voor dit rapport: de volgende dialoog begint weer bij de functie', async () => {
    const profiel = Object.freeze({ functie: 'Bestuurder', instelling: 'Radboud Universiteit' })
    await toon({ functie: profiel.functie })
    await klik(vormKnop(UITGEBREID))
    await klik(genereer())

    expect(onGenereer.mock.calls[0][1].vorm).toBe(UITGEBREID)
    expect(profiel).toEqual({ functie: 'Bestuurder', instelling: 'Radboud Universiteit' })

    await sluit()
    await toon({ functie: profiel.functie })
    expect(gekozenVorm()).toBe(KORT)
  })

  it('Kort zet standaard hooguit 2 figuren aan; meer aanzetten kan tot het maximum', async () => {
    await toon({ functie: 'Directeur' })

    expect(figuurvakjes().map(v => v.checked)).toEqual([true, true, false, false])
    expect(container.querySelector('summary').textContent).toContain('figuren: 2 van 4')

    await klik(figuurvakjes()[2])
    await klik(figuurvakjes()[3])
    await klik(genereer())
    expect(onGenereer.mock.calls[0][1]).toEqual({ vorm: KORT, beurten: [1, 2], figuren: ['a', 'b', 'c', 'd'] })
  })

  it('Uitgebreid zet alle figuren aan', async () => {
    await toon({ functie: 'Onderzoeker' })

    expect(figuurvakjes().every(v => v.checked)).toBe(true)
  })

  it('wisselen van vorm zet de standaard; een figuur die de gebruiker zelf aan- of uitzette, houdt die keuze', async () => {
    await toon({ functie: 'Onderzoeker' })
    await klik(figuurvakjes()[1]) // b uit, met de hand

    await klik(vormKnop(KORT))
    expect(figuurvakjes().map(v => v.checked)).toEqual([true, false, false, false])

    await klik(figuurvakjes()[3]) // d aan, met de hand
    await klik(vormKnop(UITGEBREID))
    expect(figuurvakjes().map(v => v.checked)).toEqual([true, false, true, true])
    await klik(vormKnop(KORT))
    expect(figuurvakjes().map(v => v.checked)).toEqual([true, false, false, true])
  })
})

// ── Het rapport per vorm ──────────────────────────────────────────────────

const LCSK = 'SKDB · Studiekeuzedatabase, versie 2026-1. Bron: Studiekeuzedatabase, Stichting Studiekeuze123 (LCSK).'
const AFKAPPING = 'Let op: van 85421NED zijn alleen de eerste 5.000 rijen geladen.'
const NIET_OPNIEUW = 'Deze figuur uit het gesprek kon niet opnieuw gemaakt worden.'
const figuur = JSON.stringify({ data: [{ type: 'bar', x: ['2023', '2024'], y: [3161, 2975] }], layout: {} })

const SPEC = {
  title: 'Instroom en marktaandeel Radboud Universiteit',
  auteur: 'gast',
  datum: '9 december 2026',
  afwijkingen: ['Je vroeg naar 2026; de laatste cijfers zijn van 2025.'],
  onderzoeksvraag: 'Hoe ontwikkelen instroom en marktaandeel van de Radboud Universiteit zich?',
  beantwoordt: ['De instroom per jaar'],
  beantwoordt_niet: [AFKAPPING, NIET_OPNIEUW, 'Voorlopige cijfers voor 2025/26 kunnen nog wijzigen.'],
  definities: [{ begrip: 'Eerstejaars', definitie: 'Voor het eerst ingeschreven bij een instelling.' }],
  visualisaties: [
    { titel: 'Eerstejaars per jaar', figure_json: figuur, toelichting: 'Ten minste 2.975 in 2024.', bron: { tekst: 'DUO · Ingeschrevenen' } },
    { titel: 'Totaal per jaar', figure_json: figuur, toelichting: '', bron: { tekst: 'DUO · Ingeschrevenen' } },
  ],
  tabellen: [{ titel: 'Ontwikkeling', toelichting: '', bron: 'DUO', kop: ['Jaar', 'Aantal'], rijen: [['2024', '≥ 2.975']] }],
  conclusie: 'De instroom daalde naar ten minste 2.975.',
  bronnen: ['DUO · Ingeschrevenen hoger onderwijs (p01hoinges)', LCSK],
  manifest: { model: 'mock/default', app: '3.0.1', vorm: KORT },
}

const doc = html => new window.DOMParser().parseFromString(html, 'text/html')
const kopjes = html => [...doc(html).querySelectorAll('.body h2.section-label')].map(h => h.textContent)
const KOPJE = {
  reikwijdte: 'Reikwijdte', definities: 'Gekozen definities', visualisaties: 'Visualisaties', tabellen: 'Tabellen',
  conclusie: 'Conclusie', bronnen: 'Bronnen',
}
const VERWACHT = JSON.parse(fixture('volgorde.json'))

describe('de volgorde van het rapport per vorm', () => {
  it('is de gedeelde volgorde van de Word-export (volgorde.json)', () => {
    expect(VOLGORDE).toEqual(VERWACHT)
  })

  it('Kort: titel, onderzoeksvraag, conclusie, figuren, dan reikwijdte, definities en bronnen; de conclusie vóór de eerste figuur', () => {
    const html = buildReportHtml({ ...SPEC, vorm: KORT })
    const d = doc(html)

    expect(d.body.getAttribute('data-vorm')).toBe(KORT)
    expect(kopjes(html)).toEqual(['Afwijking van je vraag', 'Onderzoeksvraag', ...VERWACHT.kort.map(k => KOPJE[k])])
    const conclusie = d.querySelector('.conf')
    const eersteFiguur = d.querySelector('.vis')
    expect(conclusie.compareDocumentPosition(eersteFiguur) & window.Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    // Reikwijdte, definities en bronnen staan compact achteraan.
    expect([...d.querySelectorAll('.compact .section-label')].map(h => h.textContent))
      .toEqual(['Reikwijdte', 'Gekozen definities', 'Bronnen'])
  })

  it('Uitgebreid houdt de volgorde van vóór de keuze; een rapport zonder vorm is Uitgebreid', () => {
    for (const spec of [{ ...SPEC, vorm: UITGEBREID }, { ...SPEC, vorm: undefined }, { ...SPEC, vorm: 'iets' }]) {
      const html = buildReportHtml(spec)
      expect(doc(html).body.getAttribute('data-vorm')).toBe(UITGEBREID)
      expect(kopjes(html)).toEqual([
        'Afwijking van je vraag', 'Onderzoeksvraag', 'Reikwijdte', 'Gekozen definities', 'Visualisaties', 'Tabellen',
        'Conclusie', 'Bronnen',
      ])
      expect(doc(html).querySelector('.compact')).toBeNull()
    }
  })

  it.each([KORT, UITGEBREID])('%s heeft de bronnen met de LCSK-zin, de harde voorbehouden en de verantwoording', vorm => {
    const html = buildReportHtml({ ...SPEC, vorm, manifest: { ...SPEC.manifest, vorm } })
    const d = doc(html)

    expect([...d.querySelectorAll('.bronnen li')].map(li => li.textContent)).toContain(LCSK)
    const niet = [...d.querySelectorAll('.scope-no + ul li')].map(li => li.textContent)
    expect(niet).toEqual(SPEC.beantwoordt_niet)
    expect(d.querySelector('.conf').textContent).toContain('ten minste 2.975')
    expect(d.querySelectorAll('.def')).toHaveLength(1)
    expect(d.querySelector('.afwijking').textContent).toContain('de laatste cijfers zijn van 2025')
    expect(d.querySelector('.manifest').textContent).toContain(`rapportvorm ${vorm}`)
  })
})

describe('de vorm in de verantwoording', () => {
  it.each([KORT, UITGEBREID])('manifestHtml noemt rapportvorm %s', vorm => {
    expect(manifestHtml({ model: 'mock/default', vorm })).toContain(`rapportvorm ${vorm}`)
  })

  it('een antwoord zonder vorm, of een onbekende vorm, noemt er geen', () => {
    expect(manifestHtml({ model: 'mock/default' })).not.toContain('rapportvorm')
    expect(manifestHtml({ model: 'mock/default', vorm: '<b>x</b>' })).not.toContain('rapportvorm')
  })
})

describe('Markdown volgt per vorm de volgorde van de HTML', () => {
  it.each([KORT, UITGEBREID])('%s', vorm => {
    const html = buildReportHtml({ ...SPEC, vorm })
    const rapport = rapportUitHtml(html)
    const md = rapportMarkdown(rapport)

    expect(rapport.vorm).toBe(vorm)
    const koppen = md.split('\n').filter(r => r.startsWith('## ')).map(r => r.slice(3))
    expect(koppen).toEqual([...kopjes(html), 'Herkomst'])
  })
})
