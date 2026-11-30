// #1306: het verduidelijkingsformulier zonder scherm. Wat er vooraf gekozen staat, welke vragen meedoen (alleen_bij),
// wat er naar de server gaat en welke tekst het gesprek in gaat: precies wat agent/formulier.py toetst en opslaat.
import { describe, it, expect } from 'vitest'
import {
  antwoordRegels, antwoordTekst, antwoordenUit, beginStaat, formulierStatus, formulierTekst, formulierUit, fouten, kies,
  metTekst, staatUitAntwoord, zichtbareVragen,
} from '../formulierState'
import { hasOpenClarification, originalQuestion } from '../clarificationState'
import { restorableMessages } from '../conversationStore'
import { buildHistory } from '../hooks/useChat'

const EVENT = {
  type: 'clarification',
  id: 'a1b2c3d4e5f6',
  vragen: [
    {
      sleutel: 'scope', kop: 'Instelling of woonplaats', vraag: "Over welke 'Utrecht' gaat je vraag?",
      opties: [{ label: 'Hogeschool Utrecht', aanbevolen: true }, { label: 'Universiteit Utrecht', beschrijving: 'de wo-instelling' }],
    },
    {
      sleutel: 'sector', kop: 'Sector', vraag: 'Welk deel van het onderwijs?',
      opties: [{ label: 'Hbo', aanbevolen: true }, { label: 'Mbo' }],
    },
    {
      sleutel: 'niveau', kop: 'Niveau', vraag: 'Welke mbo-niveaus?', meerdere: true,
      opties: [{ label: 'Niveau 2' }, { label: 'Niveau 3' }, { label: 'Niveau 4', aanbevolen: true }],
      alleen_bij: { vraag: 'sector', optie: 'Mbo' },
    },
  ],
  vast: true,
}
const formulier = formulierUit(EVENT)
const [SCOPE, SECTOR, NIVEAU] = formulier.vragen

describe('formulierUit', () => {
  it('neemt id en vragen over, met de vlaggen die het formulier toont', () => {
    expect(formulier.id).toBe('a1b2c3d4e5f6')
    expect(formulier.vragen.map(v => v.sleutel)).toEqual(['scope', 'sector', 'niveau'])
    expect(SCOPE.opties[1]).toEqual({ label: 'Universiteit Utrecht', beschrijving: 'de wo-instelling' })
    expect(NIVEAU).toMatchObject({ meerdere: true, alleen_bij: { vraag: 'sector', optie: 'Mbo' } })
    expect(SCOPE).toMatchObject({ meerdere: false, alleen_bij: null })
  })

  it.each([
    ['het oude formaat', { type: 'clarification', vraag: 'Welk jaar?', opties: ['2023', '2024'] }],
    ['zonder id', { ...EVENT, id: undefined }],
    ['zonder bruikbare vragen', { ...EVENT, vragen: [{ sleutel: 'x', vraag: 'X?', opties: [] }] }],
    ['met een dubbele sleutel', { ...EVENT, vragen: [EVENT.vragen[0], EVENT.vragen[0]] }],
  ])('geeft null voor %s', (_, ev) => {
    expect(formulierUit(ev)).toBeNull()
  })

  it('maakt de tekst voor het gesprek zoals de server (als_tekst)', () => {
    expect(formulierTekst(formulier)).toBe([
      "Over welke 'Utrecht' gaat je vraag? (Hogeschool Utrecht; Universiteit Utrecht; of anders)",
      'Welk deel van het onderwijs? (Hbo; Mbo; of anders)',
      'Welke mbo-niveaus? (Niveau 2; Niveau 3; Niveau 4; of anders)',
    ].join('\n'))
  })
})

describe('invullen', () => {
  it('kiest vooraf de aanbevolen optie, ook bij meerdere', () => {
    expect(beginStaat(formulier)).toEqual({
      scope: { keuzes: ['Hogeschool Utrecht'], anders: false, tekst: '' },
      sector: { keuzes: ['Hbo'], anders: false, tekst: '' },
      niveau: { keuzes: ['Niveau 4'], anders: false, tekst: '' },
    })
  })

  it('stuurt zonder iets te wijzigen de aanbevolen keuzes, zonder de verborgen vraag', () => {
    const staat = beginStaat(formulier)
    expect(zichtbareVragen(formulier, staat).map(v => v.sleutel)).toEqual(['scope', 'sector'])
    expect(antwoordenUit(formulier, staat)).toEqual({ scope: { keuze: 'Hogeschool Utrecht' }, sector: { keuze: 'Hbo' } })
    expect(fouten(formulier, staat)).toEqual({})
  })

  it('toont de vraag met alleen_bij zodra die optie gekozen is, en stuurt haar dan mee', () => {
    let staat = kies(beginStaat(formulier), SECTOR, 'Mbo')
    staat = kies(staat, NIVEAU, 'Niveau 2', true)
    expect(zichtbareVragen(formulier, staat).map(v => v.sleutel)).toEqual(['scope', 'sector', 'niveau'])
    // In de volgorde van de opties, niet van het klikken.
    expect(antwoordenUit(formulier, staat).niveau).toEqual({ keuzes: ['Niveau 2', 'Niveau 4'] })
  })

  it('telt "Anders" niet als de optie waar alleen_bij op wacht', () => {
    const staat = metTekst(kies(beginStaat(formulier), SECTOR, null), SECTOR, 'mbo en hbo')
    expect(zichtbareVragen(formulier, staat).map(v => v.sleutel)).toEqual(['scope', 'sector'])
    expect(antwoordenUit(formulier, staat).sector).toEqual({ anders: 'mbo en hbo' })
  })

  it('stuurt bij Anders zonder meerdere alleen de vrije tekst, met ingeklapte witruimte', () => {
    const staat = metTekst(kies(beginStaat(formulier), SCOPE, null), SCOPE, '  de   gemeente\nUtrecht ')
    expect(antwoordenUit(formulier, staat).scope).toEqual({ anders: 'de gemeente Utrecht' })
  })

  it('stuurt bij meerdere keuzes en anders samen, of alleen anders', () => {
    let staat = kies(kies(beginStaat(formulier), SECTOR, 'Mbo'), NIVEAU, null, true)
    staat = metTekst(staat, NIVEAU, 'entree')
    expect(antwoordenUit(formulier, staat).niveau).toEqual({ keuzes: ['Niveau 4'], anders: 'entree' })
    staat = kies(staat, NIVEAU, 'Niveau 4', false)
    expect(antwoordenUit(formulier, staat).niveau).toEqual({ anders: 'entree' })
  })

  it('meldt een leeg Anders-veld en een meerkeuzevraag zonder keuze', () => {
    let staat = kies(beginStaat(formulier), SCOPE, null)
    staat = metTekst(staat, SCOPE, '   ')
    staat = kies(kies(staat, SECTOR, 'Mbo'), NIVEAU, 'Niveau 4', false)
    expect(Object.keys(fouten(formulier, staat))).toEqual(['scope', 'niveau'])
  })

  it('zet bij Wijzig de eerdere keuzes terug', () => {
    const antwoorden = { scope: { anders: 'gemeente' }, sector: { keuze: 'Mbo' }, niveau: { keuzes: ['Niveau 2'], anders: 'entree' } }
    expect(staatUitAntwoord(formulier, antwoorden)).toEqual({
      scope: { keuzes: [], anders: true, tekst: 'gemeente' },
      sector: { keuzes: ['Mbo'], anders: false, tekst: '' },
      niveau: { keuzes: ['Niveau 2'], anders: true, tekst: 'entree' },
    })
  })
})

describe('de tekst van de gebruikersbeurt', () => {
  it('is per zichtbare vraag "Kop: waarden", de labels en dan de anders-tekst', () => {
    const antwoorden = { scope: { keuze: 'Hogeschool Utrecht' }, sector: { keuze: 'Mbo' }, niveau: { keuzes: ['Niveau 2', 'Niveau 3'], anders: 'ook  entree' } }
    expect(antwoordTekst(formulier, antwoorden)).toBe(
      'Instelling of woonplaats: Hogeschool Utrecht\nSector: Mbo\nNiveau: Niveau 2, Niveau 3, ook entree')
    expect(antwoordRegels(formulier, antwoorden).map(r => r.kop)).toEqual(['Instelling of woonplaats', 'Sector', 'Niveau'])
  })

  it('laat een vraag weg die bij dit antwoord verborgen is', () => {
    expect(antwoordTekst(formulier, { scope: { anders: 'gemeente' }, sector: { keuze: 'Hbo' } }))
      .toBe('Instelling of woonplaats: gemeente\nSector: Hbo')
  })
})

describe('formulierStatus', () => {
  const vraag = { id: 1, role: 'user', content: 'Hoeveel studenten in Utrecht?' }
  const kaart = { id: 2, role: 'assistant', content: formulierTekst(formulier), formulier, done: true, vast: true }
  const antwoorden = { scope: { keuze: 'Hogeschool Utrecht' }, sector: { keuze: 'Hbo' } }
  const antwoord = { id: 3, role: 'user', content: antwoordTekst(formulier, antwoorden), formulierAntwoord: antwoorden, formulierId: formulier.id }

  it('is open zolang de server op dit id wacht, anders verlopen', () => {
    expect(formulierStatus([vraag, kaart], 1, formulier.id)).toEqual({ status: 'open', antwoord: null, wijzigbaar: false })
    expect(formulierStatus([vraag, kaart], 1, null).status).toBe('verlopen')
    expect(formulierStatus([vraag, kaart], 1, 'ander-id').status).toBe('verlopen')
  })

  it('is beantwoord met het antwoord uit de volgende beurt; wijzigbaar alleen bij het open id', () => {
    expect(formulierStatus([vraag, kaart, antwoord], 1, formulier.id)).toEqual({ status: 'beantwoord', antwoord: antwoorden, wijzigbaar: true })
    expect(formulierStatus([vraag, kaart, antwoord], 1, null)).toEqual({ status: 'beantwoord', antwoord: antwoorden, wijzigbaar: false })
  })

  it('is voorbij als er een getypte vraag kwam; een fout telt niet', () => {
    const fout = { id: 3, role: 'user', content: 'x', isError: true }
    expect(formulierStatus([vraag, kaart, fout], 1, formulier.id).status).toBe('open')
    expect(formulierStatus([vraag, kaart, { id: 4, role: 'user', content: 'Laat maar' }], 1, formulier.id))
      .toEqual({ status: 'voorbij', antwoord: null, wijzigbaar: false })
  })

  it('ziet het antwoord als keuze bij "Anders formuleren", niet als vraag', () => {
    const tweede = { ...kaart, id: 4, formulier: { ...formulier, id: 'tweede' } }
    expect(originalQuestion([vraag, kaart, antwoord, tweede], 3)).toBe(vraag.content)
    expect(originalQuestion([vraag, kaart], 1)).toBe(vraag.content)
  })

  it('blijft na herladen bewaard en gaat als tekst mee in de geschiedenis', () => {
    const gesprek = [vraag, kaart, antwoord]
    expect(restorableMessages([vraag, { ...kaart, content: '' }])).toHaveLength(2)
    expect(buildHistory(gesprek, 20).map(m => m.content)).toEqual([vraag.content, kaart.content, antwoord.content])
  })

  it('laat de banner "kies een optie" weg: een ingeladen formulier is verlopen', () => {
    expect(hasOpenClarification([vraag, kaart])).toBe(false)
  })
})
