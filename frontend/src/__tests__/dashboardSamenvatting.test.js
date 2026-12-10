// #1538: de vaste samenvatting van 2-3 zinnen bovenaan elk dashboard, gemaakt in code uit dezelfde payload als de
// tegels, zonder taalmodel. De verwachte zinnen zijn met de hand nagerekend: Radboud (de cijfers die persona p6
// narekende: 24.134 → 23.091 ingeschrevenen, wo landelijk 342.053 → 333.743), Hogeschool Utrecht uit de fixtures en
// een mbo-instelling met een onderdrukte cel.
import { describe, it, expect, vi, afterEach } from 'vitest'
import dashboards from './fixtures/dashboards.json'
import opleidingen from './fixtures/dashboardOpleidingen.json'
import { AANBOD_VRAAG_DUIDING } from './fixtures/aanbodVraagDuiding.js'
import {
  samenvattingMijnInstelling, samenvattingNationaal, samenvattingArbeidsmarkt, samenvattingOpleidingen, MAX_ZINNEN,
  veranderingPct,
} from '../components/dashboards/shared/samenvatting'

const PERIODEN = dashboards.regio.perioden

// Radboud Universiteit: alleen het eerste en het laatste jaar, een landelijke vergelijkingsgroep (wo).
const RADBOUD = {
  instelling: 'Radboud Universiteit', gevonden: true, type: 'ho', perioden: PERIODEN, laatste_jaar: 2025,
  ingeschrevenen: { 2021: 24134, 2025: 23091 },
  eerstejaars: { 2021: 5200, 2025: 4888 },
  benchmark: { regio_type: 'nationaal', populatie: 'universiteiten in heel Nederland', totaal_regio: { 2021: 342053, 2025: 333743 } },
}

// Een mbo-instelling met een onderdrukte cel in het laatste jaar: de tegel zegt "ten minste", de zin ook.
const MBO = {
  instelling: 'ROC Midden Nederland', gevonden: true, type: 'mbo', perioden: PERIODEN, laatste_jaar: 2025,
  ingeschrevenen: { 2021: 18500, 2025: 17961 },
  eerstejaars: { 2021: 6000, 2025: 5958 },
  onderdrukt: { ingeschrevenen: { 2025: 2 }, eerstejaars: { 2025: 1 } },
  benchmark: { regio_type: 'provincie', populatie: 'mbo-instellingen in provincie Utrecht', totaal_regio: { 2021: 40000, 2025: 40000 } },
}

// Woorden die oordelen of een label van een ander onderdeel herhalen (#1538, criterium 4).
const OORDEELWOORDEN = /\b(sterk|sterke|fors|forse|zorgwekkend|schaarste|overaanbod|evenwicht|gelukkig|helaas|goed|slecht)\b/i

function geldigeZinnen(zinnen) {
  expect(zinnen.length).toBeLessThanOrEqual(MAX_ZINNEN)
  for (const zin of zinnen) {
    expect(zin).not.toMatch(/NaN|undefined|null|\[object/)
    expect(zin).not.toMatch(OORDEELWOORDEN)
    expect(zin.trim()).toMatch(/\.$/)
  }
}

describe('Mijn instelling', () => {
  it('Radboud: de drie zinnen van de bestuurder, met één decimaal en een komma', () => {
    const zinnen = samenvattingMijnInstelling(RADBOUD, 'Radboud Universiteit')
    expect(zinnen).toEqual([
      'Radboud Universiteit had in 2025/26 23.091 ingeschrevenen, 4,3% minder dan in 2021/22.',
      'Het landelijke totaal: 2,4% minder.',
      'Het aandeel in heel Nederland ging van 7,1% in 2021/22 naar 6,9% in 2025/26.',
    ])
    geldigeZinnen(zinnen)
  })

  it('Hogeschool Utrecht uit de fixtures: het regiototaal en een gelijk aandeel', () => {
    expect(samenvattingMijnInstelling(dashboards.regio, 'Hogeschool Utrecht')).toEqual([
      'Hogeschool Utrecht had in 2025/26 35.058 ingeschrevenen, 3,2% minder dan in 2023/24.',
      'Het regiototaal: 3,0% minder.',
      'Het aandeel in de regio was in 2023/24 en in 2025/26 gelijk: 44,8%.',
    ])
  })

  it('een onderdrukte cel in het laatste jaar geeft "ten minste", net als de tegel', () => {
    const zinnen = samenvattingMijnInstelling(MBO, 'ROC Midden Nederland')
    expect(zinnen[0]).toBe('ROC Midden Nederland had in 2025/26 ten minste 17.961 ingeschrevenen, 2,9% minder dan in 2021/22.')
    expect(zinnen[1]).toBe('Het regiototaal: gelijk.')
    geldigeZinnen(zinnen)
  })

  it('zonder totaal valt de zin over de groep en het aandeel weg; de eerstejaars komen erbij', () => {
    const zinnen = samenvattingMijnInstelling({ ...MBO, benchmark: {} }, 'ROC Midden Nederland')
    expect(zinnen).toEqual([
      'ROC Midden Nederland had in 2025/26 ten minste 17.961 ingeschrevenen, 2,9% minder dan in 2021/22.',
      'Eerstejaars: ten minste 5.958 in 2025/26, 0,7% minder dan in 2021/22.',
    ])
  })

  it('een payload zonder reeksen geeft geen zinnen, nooit een 0 of een lege plek', () => {
    expect(samenvattingMijnInstelling({ ...MBO, ingeschrevenen: {}, eerstejaars: undefined, benchmark: {} }, 'X')).toEqual([])
    expect(samenvattingMijnInstelling({ ...MBO, ingeschrevenen: { 2025: 17961 }, eerstejaars: undefined, benchmark: {} }, 'X')).toEqual([])
    expect(samenvattingMijnInstelling(null, 'X')).toEqual([])
    expect(samenvattingMijnInstelling({ gevonden: false }, 'X')).toEqual([])
  })
})

describe('Landelijk', () => {
  it('Hogeschool Utrecht: de plaats in de ranking en het grootste eigen aandeel', () => {
    const data = dashboards.nationaal
    const plaats = data.alle_instellingen.findIndex(i => i.naam === 'Hogeschool Utrecht') + 1
    const eigen = data.alle_instellingen[plaats - 1].ingeschrevenen
    const zinnen = samenvattingNationaal(data, 'Hogeschool Utrecht')
    expect(zinnen[0]).toBe(`Hogeschool Utrecht staat met ${eigen.toLocaleString('nl-NL')} ingeschrevenen op plaats ${plaats} van 36 hogescholen (hbo).`)
    expect(zinnen[1]).toMatch(/^Het grootste eigen aandeel is .+: \d+,\d% van alle hbo-studenten in die sector \(\d{4}\/\d{2}\)\.$/)
    geldigeZinnen(zinnen)
  })

  it('een vast voorbeeld: plaats, ten minste en het aandeel per leerweg bij het mbo', () => {
    const data = {
      instelling: 'ROC A', gevonden: true, perioden: PERIODEN, populatie: { soort: 'mbo', n: 60 },
      alle_instellingen: [{ naam: 'ROC B', ingeschrevenen: 30000 }, { naam: 'ROC A', ingeschrevenen: 20000, onderdrukt: 3 }],
      eigen_sectoren: { BOL: { 2025: 15000 }, BBL: { 2025: 5000 } },
      sectoren_landelijk: { BOL: { 2025: 300000 }, BBL: { 2025: 25000 } },
    }
    expect(samenvattingNationaal(data, 'ROC A')).toEqual([
      'ROC A staat met ten minste 20.000 ingeschrevenen op plaats 2 van 60 mbo-instellingen.',
      'Het grootste eigen aandeel is BBL: 20,0% van alle mbo-studenten in die leerweg (2025/26).',
    ])
  })

  it('zonder ranking en sectoren geen zinnen', () => {
    expect(samenvattingNationaal({ gevonden: true, populatie: { soort: 'hbo' } }, 'X')).toEqual([])
  })
})

describe('Arbeidsmarkt', () => {
  const MATCH = { ...dashboards.arbeidsmarktmatch, aanbod_vraag_duiding: AANBOD_VRAAG_DUIDING }

  it('de sector met de meeste gediplomeerden en de vacatures in de provincie, met "voorlopig"', () => {
    const zinnen = samenvattingArbeidsmarkt(MATCH, dashboards.regio)
    expect(zinnen).toEqual([
      'De meeste gediplomeerden per jaar zijn er in Economie: gemiddeld 1.865 (diplomajaren 2023 tot en met 2025).',
      'In Utrecht stonden in 2026 3e kwartaal 34.400 vacatures open (CBS, voorlopig).',
    ])
    geldigeZinnen(zinnen)
  })

  it('een onderdrukte diplomacel geeft "ten minste"; zonder regiolading valt de vacaturezin weg', () => {
    const zinnen = samenvattingArbeidsmarkt({ ...MATCH, onderdrukt: { gediplomeerden_per_sector: { ECONOMIE: 2 } } }, null)
    expect(zinnen).toEqual(['De meeste gediplomeerden per jaar zijn er in Economie: gemiddeld ten minste 1.865 (diplomajaren 2023 tot en met 2025).'])
  })

  it('geen label als schaarste of overaanbod, en zonder data geen zinnen', () => {
    for (const zin of samenvattingArbeidsmarkt(MATCH, dashboards.regio)) expect(zin).not.toMatch(OORDEELWOORDEN)
    expect(samenvattingArbeidsmarkt({ gevonden: true }, { vacatureaanbod: {} })).toEqual([])
  })
})

describe('Opleidingen', () => {
  it('de tellingen van het overzicht, zonder gemiddelde of rangorde', () => {
    const data = { aantallen: { opleidingen: 160, vormen: 230, met_nse: 190, numerus_fixus: 12 } }
    expect(samenvattingOpleidingen(data)).toEqual([
      '160 opleidingen in 230 vormen in de Studiekeuzedatabase; 12 met numerus fixus.',
      '190 van de 230 vormen hebben een NSE-oordeel.',
    ])
  })

  it('nul numerus fixus is "geen", niet een losse 0', () => {
    const [eerste] = samenvattingOpleidingen({ aantallen: { opleidingen: 1, vormen: 1, met_nse: 1, numerus_fixus: 0 } })
    expect(eerste).toBe('1 opleiding in 1 vorm in de Studiekeuzedatabase; geen met numerus fixus.')
  })

  it('zonder aantallen geen zinnen', () => {
    expect(samenvattingOpleidingen({})).toEqual([])
    expect(samenvattingOpleidingen({ melding: opleidingen.buiten_register?.melding ?? 'Niet in de Studiekeuzedatabase.' })).toEqual([])
  })
})

describe('puur, zonder netwerk', () => {
  afterEach(() => vi.restoreAllMocks())

  it('geen fetch en geen WebSocket bij het maken van de zinnen', () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(() => { throw new Error('geen netwerk') })
    samenvattingMijnInstelling(RADBOUD, 'Radboud Universiteit')
    samenvattingNationaal(dashboards.nationaal, 'Hogeschool Utrecht')
    samenvattingArbeidsmarkt(dashboards.arbeidsmarktmatch, dashboards.regio)
    samenvattingOpleidingen({ aantallen: { opleidingen: 2, vormen: 3, met_nse: 1, numerus_fixus: 0 } })
    expect(fetchSpy).not.toHaveBeenCalled()
  })

  it('dezelfde invoer geeft dezelfde zinnen', () => {
    expect(samenvattingMijnInstelling(RADBOUD, 'Radboud Universiteit')).toEqual(samenvattingMijnInstelling(RADBOUD, 'Radboud Universiteit'))
  })

  it('veranderingPct rondt op één decimaal en weigert een basis van 0', () => {
    expect(veranderingPct(24134, 23091)).toBe(-4.3)
    expect(veranderingPct(0, 5)).toBeNull()
    expect(veranderingPct(100, 100)).toBe(0)
  })
})
