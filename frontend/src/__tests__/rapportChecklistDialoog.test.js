// @vitest-environment jsdom
// #908: de dialoog bij "Genereer rapport" toont boven het veld met de onderzoeksvraag een checklist van de beurten met
// data. Alles staat aan; de gebruiker zet uit wat niet in het rapport hoort. Het veld blijft van de gebruiker.
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import axe from 'axe-core'
import OnderzoeksvraagDialoog from '../components/OnderzoeksvraagDialoog'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const ITEMS = [
  { beurt: 1, vraag: 'Hoeveel studenten heeft de UU?', bronnen: ['DUO — Ingeschrevenen (p01hoinges)'], bouwt_voort_op: [] },
  { beurt: 2, vraag: 'Even wat anders: het wo-rendement', bronnen: ['CBS — Rendement (83285NED)'], bouwt_voort_op: [] },
  { beurt: 3, vraag: 'Alleen de vrouwen', bronnen: ['DUO — Ingeschrevenen (p01hoinges)'], bouwt_voort_op: [1] },
]
const KLAAR = { status: 'klaar', items: ITEMS }
const VOORSTEL = 'Hoeveel studenten heeft de UU?'

let root
let container
let onGenereer
let onClose

function zetSchermbreedte(isKlein) {
  window.matchMedia = q => ({ matches: isKlein && q.includes('600px'), media: q, addEventListener() {}, removeEventListener() {} })
}

async function toon(checklist) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => {
    root.render(createElement(OnderzoeksvraagDialoog, { voorstel: VOORSTEL, max: 4000, checklist, onGenereer, onClose }))
  })
}

beforeEach(() => {
  onGenereer = vi.fn()
  onClose = vi.fn()
  zetSchermbreedte(false)
})

afterEach(async () => {
  if (root) await act(async () => root.unmount())
  container?.remove()
  root = null
  delete window.matchMedia
})

// De checklist; de keuze van de vorm (#997) is een eigen fieldset.
const set = () => container.querySelector('fieldset.rapport-keuze-set')
const vakjes = () => [...container.querySelectorAll('input[type="checkbox"]')]
const genereer = () => [...container.querySelectorAll('button')].find(b => b.textContent === 'Maak')
const veld = () => container.querySelector('textarea')
const klik = el => act(async () => { el.click() })

describe('de checklist in de dialoog (#908)', () => {
  it('is een fieldset met een zichtbare legend, boven het veld', async () => {
    await toon(KLAAR)

    expect(set().querySelector('legend').textContent).toBe('Welke vragen met data horen in het rapport?')
    expect(set().compareDocumentPosition(veld()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('heeft per beurt een vakje met de vraag als naam en de bron als beschrijving', async () => {
    await toon(KLAAR)

    expect(vakjes()).toHaveLength(3)
    const [eerste, , derde] = vakjes()
    expect(eerste.labels[0].textContent).toContain('Hoeveel studenten heeft de UU?')
    const beschrijving = document.getElementById(eerste.getAttribute('aria-describedby')).textContent
    expect(beschrijving).toBe('DUO — Ingeschrevenen (p01hoinges)')
    // Een beurt die voortbouwt zegt dat, en dat die bron blijft staan.
    expect(document.getElementById(derde.getAttribute('aria-describedby')).textContent)
      .toContain('Bouwt voort op “Hoeveel studenten heeft de UU?”. Die bron blijft vermeld.')
  })

  it('zet alles standaard aan en kiest niets op een gok', async () => {
    await toon(KLAAR)

    expect(vakjes().map(v => v.checked)).toEqual([true, true, true])
    expect(container.querySelector('summary').textContent).toBe('Vragen in het rapport: 3 van 3')
  })

  it('de vakjes zijn gewone focusbare invoer: het toetsenbord doet de rest (Tab, Spatie)', async () => {
    await toon(KLAAR)

    for (const v of vakjes()) {
      expect(v.tabIndex).toBe(0)
      expect(v.disabled).toBe(false)
    }
    expect(veld().tabIndex).toBe(0)
  })

  it('de focus blijft in het veld, met de cursor achteraan', async () => {
    await toon(KLAAR)

    expect(document.activeElement).toBe(veld())
    expect(veld().selectionStart).toBe(VOORSTEL.length)
  })

  it('Genereer stuurt de beurten mee die aanstaan, naast de tekst van het veld', async () => {
    await toon(KLAAR)
    await klik(vakjes()[1])

    expect(vakjes().map(v => v.checked)).toEqual([true, false, true])
    expect(container.querySelector('summary').textContent).toBe('Vragen in het rapport: 2 van 3')
    await klik(genereer())

    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [1, 3], figuren: [] })
  })

  it('alles aan stuurt alle beurten mee (de server leest dat als het hele gesprek)', async () => {
    await toon(KLAAR)

    await klik(genereer())

    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [1, 2, 3], figuren: [] })
  })

  it('een beurt weer aanzetten kan', async () => {
    await toon(KLAAR)
    await klik(vakjes()[1])
    await klik(vakjes()[1])

    expect(vakjes().map(v => v.checked)).toEqual([true, true, true])
  })

  it('alles uit kan niet worden verstuurd, en de melding zegt waarom', async () => {
    await toon(KLAAR)
    for (const v of vakjes()) await klik(v)

    const melding = container.querySelector('[role="alert"]')
    expect(melding.textContent).toContain('Kies minstens één vraag met data voor het rapport')
    expect(genereer().getAttribute('aria-disabled')).toBe('true')
    expect(genereer().getAttribute('aria-describedby')).toBe(melding.id)
    expect(set().getAttribute('aria-describedby')).toBe(melding.id)

    await klik(genereer())
    expect(onGenereer).not.toHaveBeenCalled()

    // Eén vakje weer aan: de melding is weg en het rapport kan.
    await klik(vakjes()[0])
    expect(container.querySelector('[role="alert"]')).toBeNull()
    expect(genereer().hasAttribute('aria-disabled')).toBe(false)
    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [1], figuren: [] })
  })

  it('Enter in het veld genereert met de gekozen beurten', async () => {
    await toon(KLAAR)
    await klik(vakjes()[2])

    await act(async () => { veld().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })) })
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [1, 2], figuren: [] })
  })

  it('het veld wordt niet herschreven door de keuze', async () => {
    await toon(KLAAR)
    await klik(vakjes()[0])
    await klik(vakjes()[1])

    expect(veld().value).toBe(VOORSTEL)
  })

  it('op een telefoon begint de lijst ingeklapt, op een groot scherm open', async () => {
    await toon(KLAAR)
    expect(container.querySelector('details').open).toBe(true)
    await act(async () => root.unmount())
    container.remove()

    zetSchermbreedte(true)
    await toon(KLAAR)
    expect(container.querySelector('details').open).toBe(false)
  })
})

// #1522: met een voorstel dat van de aangevinkte beurten afhangt, volgt het veld het aan- en uitvinken, tot de
// gebruiker zelf in het veld typt.
describe('het voorstel volgt de keuze (#1522)', () => {
  const LAATSTE = 'Alleen de vrouwen, per jaar'
  const voorstel = aan => (aan === null ? LAATSTE : aan.length >= 2 ? ITEMS.find(i => aan.includes(i.beurt)).vraag : LAATSTE)

  async function toonMet(checklist) {
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
    await act(async () => {
      root.render(createElement(OnderzoeksvraagDialoog, { voorstel, max: 4000, checklist, onGenereer, onClose }))
    })
  }

  async function typ(tekst) {
    const zet = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set
    await act(async () => {
      zet.call(veld(), tekst)
      veld().dispatchEvent(new Event('input', { bubbles: true }))
    })
  }

  it('met alles aan de eerste vraag, en het veld volgt het uit- en aanvinken', async () => {
    await toonMet(KLAAR)
    expect(veld().value).toBe(ITEMS[0].vraag)

    await klik(vakjes()[0])
    expect(veld().value).toBe(ITEMS[1].vraag)
    await klik(vakjes()[1])
    expect(veld().value).toBe(LAATSTE)
    await klik(vakjes()[0])
    expect(veld().value).toBe(ITEMS[0].vraag)

    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(ITEMS[0].vraag, { vorm: 'uitgebreid', beurten: [1, 3], figuren: [] })
  })

  it('volgt de checklist die binnenkomt nadat de dialoog openging', async () => {
    await toonMet({ status: 'laden', items: [] })
    expect(veld().value).toBe(LAATSTE)

    await act(async () => {
      root.render(createElement(OnderzoeksvraagDialoog, { voorstel, max: 4000, checklist: KLAAR, onGenereer, onClose }))
    })
    expect(veld().value).toBe(ITEMS[0].vraag)
  })

  it('na typen blijft het veld van de gebruiker', async () => {
    await toonMet(KLAAR)
    await typ('Mijn eigen vraag')
    await klik(vakjes()[0])
    await klik(vakjes()[1])

    expect(veld().value).toBe('Mijn eigen vraag')
    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith('Mijn eigen vraag', { vorm: 'uitgebreid', beurten: [3], figuren: [] })
  })

  it('een leeggemaakt veld blijft leeg', async () => {
    await toonMet(KLAAR)
    await typ('')
    await klik(vakjes()[0])

    expect(veld().value).toBe('')
  })
})

describe('zonder keuze te maken (#908)', () => {
  it.each([
    ['geen beurten met data', { status: 'klaar', items: [] }],
    ['één beurt met data', { status: 'klaar', items: [ITEMS[0]] }],
    ['nog niet gevraagd', null],
  ])('%s: alleen het veld, en Genereer stuurt geen beurten', async (_naam, checklist) => {
    await toon(checklist)

    expect(set()).toBeNull()
    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid' })
  })

  it('tijdens het laden wacht Genereer, met een melding', async () => {
    await toon({ status: 'laden', items: [] })

    expect(container.querySelector('[role="status"]').textContent).toContain('worden opgehaald')
    expect(genereer().getAttribute('aria-disabled')).toBe('true')
    await klik(genereer())
    expect(onGenereer).not.toHaveBeenCalled()
  })

  it('bij een fout zegt de dialoog dat het hele gesprek wordt gebruikt, zonder figuren, en Genereer werkt', async () => {
    await toon({ status: 'fout', items: [] })

    expect(container.querySelector('[role="status"]').textContent)
      .toBe('De vragen met data konden niet worden opgehaald. Het rapport gebruikt het hele gesprek, zonder figuren.')
    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid' })
  })

  it('de lijst die na het openen binnenkomt staat ook helemaal aan', async () => {
    await toon({ status: 'laden', items: [] })
    await act(async () => {
      root.render(createElement(OnderzoeksvraagDialoog, { voorstel: VOORSTEL, max: 4000, checklist: KLAAR, onGenereer, onClose }))
    })

    expect(vakjes().map(v => v.checked)).toEqual([true, true, true])
    expect(document.activeElement).toBe(veld())
  })
})

describe('figuren in de checklist (#993)', () => {
  const MET_FIGUREN = {
    status: 'klaar',
    items: [
      { ...ITEMS[0], figuren: [{ id: 'f1', titel: 'Instroom UU' }, { id: 'f2', titel: 'Instroom als staven' }] },
      ITEMS[1],
      { ...ITEMS[2], figuren: [{ id: 'f3', titel: 'Vrouwen per jaar' }] },
    ],
  }
  const figuurvakjes = () => [...container.querySelectorAll('.rapport-keuze-figuren input[type="checkbox"]')]
  const vraagvakjes = () => vakjes().filter(v => !v.closest('.rapport-keuze-figuren'))

  it('toont de figuren onder hun vraag, met hun titel als naam, en alles aan', async () => {
    await toon(MET_FIGUREN)

    expect(figuurvakjes().map(v => v.labels[0].textContent)).toEqual([
      'Figuur: Instroom UU', 'Figuur: Instroom als staven', 'Figuur: Vrouwen per jaar',
    ])
    expect(figuurvakjes().every(v => v.checked)).toBe(true)
    expect(container.querySelector('summary').textContent).toBe('Vragen in het rapport: 3 van 3 · figuren: 3 van 3')
    // Het rapport tekent zelf niets meer (besluit 18-11): de dialoog zegt dat alleen de aangevinkte figuren meegaan.
    expect(container.textContent)
      .toContain('Het rapport toont alleen de aangevinkte figuren en tabellen uit het gesprek en tekent er zelf geen.')
  })

  it('zonder figuren in het gesprek noemt de dialoog geen figuren', async () => {
    await toon(KLAAR)

    expect(container.textContent).not.toContain('figuren')
  })

  it('Genereer stuurt de figuren mee die aanstaan', async () => {
    await toon(MET_FIGUREN)
    await klik(figuurvakjes()[1])

    await klik(genereer())

    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [1, 2, 3], figuren: ['f1', 'f3'] })
  })

  it('een vraag uit zet haar figuren uit', async () => {
    await toon(MET_FIGUREN)
    await klik(vraagvakjes()[0])

    expect(figuurvakjes().map(v => v.checked)).toEqual([false, false, true])
    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [2, 3], figuren: ['f3'] })
  })

  it('een figuur aan zet haar vraag weer aan', async () => {
    await toon(MET_FIGUREN)
    await klik(vraagvakjes()[2])
    expect(vraagvakjes()[2].checked).toBe(false)

    await klik(figuurvakjes()[2])

    expect(vraagvakjes()[2].checked).toBe(true)
    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [1, 2, 3], figuren: ['f1', 'f2', 'f3'] })
  })

  it('één vraag met een figuur is al een keuze', async () => {
    await toon({ status: 'klaar', items: [MET_FIGUREN.items[2]] })

    expect(set()).not.toBeNull()
    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [3], figuren: ['f3'] })
  })

  it('meer dan vier figuren kan niet worden verstuurd, en de melding zegt het', async () => {
    const vijf = { ...ITEMS[0], figuren: ['a', 'b', 'c', 'd', 'e'].map(id => ({ id, titel: `Figuur ${id}` })) }
    await toon({ status: 'klaar', items: [vijf] })

    const melding = container.querySelector('[role="alert"]')
    expect(melding.textContent)
      .toBe('Kies hoogstens 4 figuren voor het rapport. Nu staan er 5 aan: zet er figuren uit in de lijst.')
    expect(genereer().getAttribute('aria-disabled')).toBe('true')
    expect(genereer().getAttribute('aria-describedby')).toBe(melding.id)
    await klik(genereer())
    expect(onGenereer).not.toHaveBeenCalled()

    await klik(figuurvakjes()[4])
    expect(container.querySelector('[role="alert"]')).toBeNull()
    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [1], figuren: ['a', 'b', 'c', 'd'] })
  })

  it('op een telefoon staat de lijst open zolang er te veel figuren aan staan', async () => {
    zetSchermbreedte(true)
    const vijf = { ...ITEMS[0], figuren: ['a', 'b', 'c', 'd', 'e'].map(id => ({ id, titel: `Figuur ${id}` })) }
    await toon({ status: 'klaar', items: [vijf] })

    expect(container.querySelector('details').open).toBe(true)
  })

  it('op een telefoon blijft de lijst dicht als er niets te verhelpen is', async () => {
    zetSchermbreedte(true)
    await toon(MET_FIGUREN)

    expect(container.querySelector('details').open).toBe(false)
  })
})

describe('restpunten van de checklist (#1045)', () => {
  const figuurvakjes = () => [...container.querySelectorAll('.rapport-keuze-figuren input[type="checkbox"]')]
  const vraagvakjes = () => vakjes().filter(v => !v.closest('.rapport-keuze-figuren'))
  const beschrijving = vakje => document.getElementById(vakje.getAttribute('aria-describedby'))?.textContent ?? ''
  const metFiguren = (aantal, eigen = {}) => ({
    status: 'klaar',
    items: [{ ...ITEMS[0], figuren: Array.from({ length: aantal }, (_, i) => ({ id: `f${i}`, titel: `Figuur ${i}` })), ...eigen }],
  })

  it('op een telefoon (375 px) blijft de lijst open als je van vijf naar vier figuren gaat', async () => {
    zetSchermbreedte(true)
    await toon(metFiguren(5))
    expect(container.querySelector('details').open).toBe(true)

    await klik(figuurvakjes()[4])

    expect(figuurvakjes().filter(v => v.checked)).toHaveLength(4)
    expect(container.querySelector('[role="alert"]')).toBeNull()
    expect(container.querySelector('details').open).toBe(true)
  })

  it('op een telefoon met vier figuren begint de lijst nog steeds dicht, op een groot scherm open', async () => {
    zetSchermbreedte(true)
    await toon(metFiguren(4))
    expect(container.querySelector('details').open).toBe(false)
    await act(async () => root.unmount())
    container.remove()

    zetSchermbreedte(false)
    await toon(metFiguren(4))
    expect(container.querySelector('details').open).toBe(true)
  })

  const MEER = {
    status: 'klaar',
    items: [
      ITEMS[0],
      { ...ITEMS[1], figuren: [{ id: 'samen', titel: 'Rendement naast instroom', beurten: [1, 2] }] },
      ITEMS[2],
    ],
  }

  it('een figuur met data uit beurt 1 en 2 vinkt beide aan, en ze gaan allebei mee', async () => {
    await toon(MEER)
    await klik(vraagvakjes()[0])
    await klik(vraagvakjes()[1])
    expect(vraagvakjes().map(v => v.checked)).toEqual([false, false, true])
    expect(figuurvakjes()[0].checked).toBe(false)

    await klik(figuurvakjes()[0])

    expect(vraagvakjes().map(v => v.checked)).toEqual([true, true, true])
    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [1, 2, 3], figuren: ['samen'] })
  })

  it('de meegetrokken beurt zegt voor welke figuur ze nodig is, alleen zolang die figuur aanstaat', async () => {
    await toon(MEER)

    expect(beschrijving(vraagvakjes()[0])).toContain('Nodig voor figuur “Rendement naast instroom”.')
    expect(beschrijving(vraagvakjes()[1])).not.toContain('Nodig voor')
    expect(beschrijving(vraagvakjes()[2])).not.toContain('Nodig voor')

    await klik(figuurvakjes()[0])
    expect(beschrijving(vraagvakjes()[0])).not.toContain('Nodig voor')
  })

  it('de meegetrokken beurt uitzetten zet de figuur uit: het rapport rust nooit op een beurt die uit staat', async () => {
    await toon(MEER)

    await klik(vraagvakjes()[0])

    expect(figuurvakjes()[0].checked).toBe(false)
    await klik(genereer())
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [2, 3], figuren: [] })
  })

  it('een ouder antwoord zonder beurten bij de figuur valt terug op haar eigen beurt', async () => {
    await toon({ status: 'klaar', items: [ITEMS[0], { ...ITEMS[1], figuren: [{ id: 'oud', titel: 'Oud' }] }] })
    await klik(vraagvakjes()[0])
    await klik(vraagvakjes()[1])

    await klik(figuurvakjes()[0])

    expect(vraagvakjes().map(v => v.checked)).toEqual([false, true])
    expect(container.textContent).not.toContain('Nodig voor')
  })

  it('twee figuren met dezelfde titel hebben een ander label; een unieke titel niet', async () => {
    await toon({
      status: 'klaar',
      items: [
        { ...ITEMS[0], figuren: [{ id: 'a', titel: 'Instroom' }, { id: 'b', titel: 'Uitval' }] },
        { ...ITEMS[1], figuren: [{ id: 'c', titel: 'Instroom' }] },
      ],
    })

    expect(figuurvakjes().map(v => v.labels[0].textContent))
      .toEqual(['Figuur: Instroom (1)', 'Figuur: Uitval', 'Figuur: Instroom (2)'])
  })
})

describe('grafiektype per figuur (#996)', () => {
  const LIJN = {
    id: 'f1', titel: 'Instroom per jaar', soort: 'line',
    opties: [{ soort: 'line', label: 'Lijngrafiek' }, { soort: 'bar', label: 'Staafgrafiek' }],
    aanbevolen: { soort: 'line', reden: 'omdat de as schooljaren/jaren is' },
  }
  const SANKEY = {
    id: 'f2', titel: 'Doorstroom naar het hbo', soort: 'sankey',
    opties: [{ soort: 'sankey', label: 'Sankey-diagram' }, { soort: 'bar', label: 'Staafgrafiek' }],
    aanbevolen: { soort: 'sankey', reden: 'omdat de data stromen van herkomst naar bestemming zijn' },
  }
  const SCRIPT = { id: 'f3', titel: 'Eigen analyse', soort: null, opties: [], aanbevolen: null }
  const MET_SOORTEN = {
    status: 'klaar',
    items: [{ ...ITEMS[0], figuren: [LIJN, SANKEY] }, ITEMS[1], { ...ITEMS[2], figuren: [SCRIPT] }],
  }
  const keuzes = () => [...container.querySelectorAll('select')]
  const figuurvakjes = () => [...container.querySelectorAll('.rapport-keuze-figuren input[type="checkbox"]')]
  const kies = (select, waarde) => act(async () => {
    select.value = waarde
    select.dispatchEvent(new Event('change', { bubbles: true }))
  })

  it('heeft onder elke figuur met keuze een select "Soort grafiek", met het type uit de chat als standaard', async () => {
    await toon(MET_SOORTEN)

    expect(keuzes()).toHaveLength(2)
    const [lijn, sankey] = keuzes()
    expect(lijn.labels[0].textContent).toBe('Soort grafiek')
    expect(lijn.value).toBe('line')
    expect(sankey.value).toBe('sankey')
    expect([...lijn.options].map(o => [o.value, o.textContent])).toEqual([
      ['line', 'Lijngrafiek (aanbevolen)'], ['bar', 'Staafgrafiek'],
    ])
    // De select staat onder de regel van haar figuur, in hetzelfde lijstitem.
    const item = lijn.closest('li')
    expect(item.querySelector('.rapport-keuze-figuur').textContent).toBe('Figuur: Instroom per jaar')
    expect(item.querySelector('label').compareDocumentPosition(lijn) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('noemt het aanbevolen type met de reden, als beschrijving van de select', async () => {
    await toon(MET_SOORTEN)

    const [lijn, sankey] = keuzes()
    expect(document.getElementById(lijn.getAttribute('aria-describedby')).textContent)
      .toBe('Aanbevolen: Lijngrafiek, omdat de as schooljaren/jaren is.')
    expect(document.getElementById(sankey.getAttribute('aria-describedby')).textContent)
      .toBe('Aanbevolen: Sankey-diagram, omdat de data stromen van herkomst naar bestemming zijn.')
  })

  it('een figuur zonder keuze zegt dat ze vast is', async () => {
    await toon(MET_SOORTEN)

    const vakje = figuurvakjes()[2]
    expect(vakje.closest('li').querySelector('select')).toBeNull()
    expect(document.getElementById(vakje.getAttribute('aria-describedby')).textContent).toBe('Vaste figuur uit het gesprek')
    // Een figuur met keuze heeft die regel niet.
    expect(figuurvakjes()[0].hasAttribute('aria-describedby')).toBe(false)
  })

  it('een oudere checklist zonder opties toont geen select', async () => {
    await toon({ status: 'klaar', items: [{ ...ITEMS[0], figuren: [{ id: 'oud', titel: 'Oud' }] }] })

    expect(keuzes()).toHaveLength(0)
  })

  it('de select staat uit zolang haar figuur uit staat', async () => {
    await toon(MET_SOORTEN)
    expect(keuzes()[0].disabled).toBe(false)

    await klik(figuurvakjes()[0])

    expect(keuzes()[0].disabled).toBe(true)
    expect(keuzes()[1].disabled).toBe(false)
  })

  it('zonder ander type stuurt Genereer geen soorten mee', async () => {
    await toon(MET_SOORTEN)

    await klik(genereer())

    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [1, 2, 3], figuren: ['f1', 'f2', 'f3'] })
  })

  it('een ander type gaat mee, alleen voor de figuren die anders zijn', async () => {
    await toon(MET_SOORTEN)

    await kies(keuzes()[1], 'bar')
    await klik(genereer())

    expect(keuzes()[1].value).toBe('bar')
    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [1, 2, 3], figuren: ['f1', 'f2', 'f3'], soorten: { f2: 'bar' } })
  })

  it('terug naar het type uit de chat, of de figuur uit: dan gaat het type niet mee', async () => {
    await toon(MET_SOORTEN)

    await kies(keuzes()[0], 'bar')
    await kies(keuzes()[1], 'bar')
    await kies(keuzes()[0], 'line')
    await klik(figuurvakjes()[1])
    await klik(genereer())

    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [1, 2, 3], figuren: ['f1', 'f3'] })
  })

  it('een type dat niet in de opties staat, gaat nooit mee', async () => {
    await toon(MET_SOORTEN)

    await kies(keuzes()[0], 'pie')
    await klik(genereer())

    expect(onGenereer).toHaveBeenCalledExactlyOnceWith(VOORSTEL, { vorm: 'uitgebreid', beurten: [1, 2, 3], figuren: ['f1', 'f2', 'f3'] })
  })
})

describe('toegankelijkheid van de dialoog (#908)', () => {
  // jsdom rekent geen layout, dus axe meet hier geen contrast; wat het wel ziet (namen, rollen, labels, fieldset,
  // legend, beschrijvingen, aria) faalt op serious en critical, zoals in toegankelijkheidApp.test.js.
  async function bevindingen() {
    const { violations } = await axe.run(container, {
      runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
      rules: { region: { enabled: false }, 'html-has-lang': { enabled: false } },
    })
    return violations.map(v => `${v.id}: ${v.nodes.map(n => n.target.join(' ')).join(', ')}`)
  }

  it.each([
    ['met de checklist, open', () => KLAAR, false],
    ['met de checklist, ingeklapt op een telefoon', () => KLAAR, true],
    ['met alles uitgezet en de melding', () => KLAAR, false, true],
    ['met figuren (#993)', () => ({ status: 'klaar', items: [{ ...ITEMS[0], figuren: [{ id: 'f1', titel: 'T' }] }, ITEMS[1]] }), false],
    ['met een grafiektype per figuur (#996)', () => ({
      status: 'klaar',
      items: [{ ...ITEMS[0], figuren: [{
        id: 'f1', titel: 'T', soort: 'line',
        opties: [{ soort: 'line', label: 'Lijngrafiek' }, { soort: 'bar', label: 'Staafgrafiek' }],
        aanbevolen: { soort: 'line', reden: 'omdat de as schooljaren/jaren is' },
      }, { id: 'f2', titel: 'S', soort: null, opties: [], aanbevolen: null }] }, ITEMS[1]],
    }), true],
    ['met een meegetrokken beurt (#1045)', () => ({ status: 'klaar', items: [ITEMS[0], { ...ITEMS[1], figuren: [{ id: 'f1', titel: 'T', beurten: [1, 2] }] }] }), false],
    ['tijdens het laden', () => ({ status: 'laden', items: [] }), false],
    ['bij een fout', () => ({ status: 'fout', items: [] }), false],
    ['zonder checklist', () => ({ status: 'klaar', items: [] }), false],
  ])('heeft geen bevindingen %s', async (_naam, checklist, smal, allesUit = false) => {
    zetSchermbreedte(smal)
    await toon(checklist())
    if (allesUit) for (const v of vakjes()) await klik(v)

    expect(await bevindingen()).toEqual([])
  })
})

// #1618: een beurt waarvan het antwoord stopte vóór de controle (stopknop, tijdsgrens), bleef in de checklist staan
// als elke gecontroleerde beurt. De server zegt het nu (`niet_gecontroleerd`); de regel onder de vraag noemt het.
describe('een beurt die niet gecontroleerd is (#1618)', () => {
  const GESTOPT = [ITEMS[0], { ...ITEMS[1], niet_gecontroleerd: true }]

  it('zegt bij die vraag dat het antwoord niet gecontroleerd is, en alleen daar', async () => {
    await toon({ status: 'klaar', items: GESTOPT })
    const [eerste, tweede] = [...set().querySelectorAll(':scope > ul > li')]
    expect(tweede.querySelector('.rapport-keuze-bron').textContent).toContain('Antwoord gestopt, niet gecontroleerd')
    expect(eerste.textContent).not.toContain('niet gecontroleerd')
    // De regel beschrijft het vakje: een schermlezer hoort het bij die vraag.
    const vakje = tweede.querySelector('input[type="checkbox"]')
    expect(vakje.getAttribute('aria-describedby')).toBe(tweede.querySelector('.rapport-keuze-bron').id)
    // De beurt blijft te kiezen, en staat zoals elke beurt eerst aan.
    expect(vakje.checked).toBe(true)
  })
})
