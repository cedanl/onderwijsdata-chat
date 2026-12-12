import { describe, it, expect } from 'vitest'
import {
  ariaTekst, dagVernieuwing, niveau, opMelding, totNieuweDag, verbruikUit, vernieuwing, waarschuwing,
} from '../verbruik'

// De stand uit het event `usage` of GET /api/usage (#1462, #1463).
const stand = (extra = {}) => ({
  periode: 'dag', percentage: 62, vragen_over: 28, reset: 'morgen om 01:00', dag: 62, maand: 20, melding: null, ...extra,
})

describe('verbruikUit (#1463)', () => {
  it('neemt de stand over in de vorm van de client', () => {
    expect(verbruikUit(stand())).toEqual({
      periode: 'dag', percentage: 62, vragenOver: 28, reset: 'morgen om 01:00', dag: 62, maand: 20, melding: null,
    })
  })

  it('geeft null zonder stand: 204, een gast, een onbekende vorm', () => {
    expect(verbruikUit(null)).toBeNull()
    expect(verbruikUit(undefined)).toBeNull()
    expect(verbruikUit({})).toBeNull()
    expect(verbruikUit(stand({ periode: 'jaar' }))).toBeNull()
    expect(verbruikUit(stand({ percentage: '62' }))).toBeNull()
    expect(verbruikUit(stand({ vragen_over: -1 }))).toBeNull()
  })

  it('kapt het percentage op 100 en laat een periode zonder budget leeg', () => {
    const v = verbruikUit(stand({ percentage: 140, dag: 140, maand: null }))
    expect(v.percentage).toBe(100)
    expect(v.dag).toBe(100)
    expect(v.maand).toBeNull()
  })
})

describe('niveau (#1463)', () => {
  it.each([[0, 'ok'], [79, 'ok'], [80, 'bijna'], [94, 'bijna'], [95, 'krap'], [99, 'krap'], [100, 'op']])(
    '%i%% is %s', (percentage, verwacht) => {
      expect(niveau(verbruikUit(stand({ percentage })))).toBe(verwacht)
    })

  it('zonder stand is er niets aan de hand', () => {
    expect(niveau(null)).toBe('ok')
  })
})

describe('teksten (#1463)', () => {
  it('zegt de schermlezer percentage, periode en vragen', () => {
    expect(ariaTekst(verbruikUit(stand()))).toBe('62 procent van het dagbudget gebruikt, nog ongeveer 28 vragen')
    expect(ariaTekst(verbruikUit(stand({ periode: 'maand', percentage: 90, vragen_over: 1 }))))
      .toBe('90 procent van het maandbudget gebruikt, nog ongeveer 1 vraag')
  })

  it('waarschuwt met de vragen van vandaag, of van deze maand', () => {
    expect(waarschuwing(verbruikUit(stand({ percentage: 85, vragen_over: 3 }))))
      .toBe('Bijna op: nog ongeveer 3 vragen vandaag. Zware vragen kosten meer.')
    expect(waarschuwing(verbruikUit(stand({ periode: 'maand', percentage: 96, vragen_over: 2, reset: '1 januari' }))))
      .toBe('Bijna op: nog ongeveer 2 vragen deze maand. Zware vragen kosten meer.')
  })

  it('neemt op 100% de melding van de server over', () => {
    const melding = 'Je hebt het budget voor vandaag bereikt. Morgen om 01:00 kun je weer vragen stellen; je gesprekken en rapporten blijven gewoon staan.'
    expect(opMelding(verbruikUit(stand({ percentage: 100, vragen_over: 0, melding })))).toBe(melding)
  })

  it('zegt wanneer het budget vernieuwt', () => {
    expect(vernieuwing(verbruikUit(stand()))).toBe('morgen om 01:00')
    expect(vernieuwing(verbruikUit(stand({ periode: 'maand', reset: '1 januari' })))).toBe('op 1 januari')
  })
})

// #1673: de dag van het budget wisselt om middernacht UTC, dat is 01:00 (zomer 02:00) in Nederland; "morgen" was
// tussen middernacht en dat moment fout.
describe('dagVernieuwing (#1673)', () => {
  it.each([
    [Date.UTC(2026, 0, 15, 22, 30), 'morgen om 01:00'], // 23:30 NL
    [Date.UTC(2026, 0, 15, 23, 30), 'vandaag om 01:00'], // 00:30 NL
    [Date.UTC(2026, 0, 16, 0, 30), 'morgen om 01:00'], // 01:30 NL
    [Date.UTC(2026, 6, 15, 21, 30), 'morgen om 02:00'], // zomer, 23:30 NL
    [Date.UTC(2026, 6, 15, 22, 30), 'vandaag om 02:00'], // zomer, 00:30 NL
    [Date.UTC(2026, 6, 16, 0, 30), 'morgen om 02:00'], // zomer, 02:30 NL
  ])('om %i: %s', (nu, tekst) => {
    expect(dagVernieuwing(nu)).toBe(tekst)
  })

  it('zegt zonder tekst van de server niet vast "morgen", maar het moment in Nederlandse tijd', () => {
    const nacht = Date.UTC(2026, 0, 15, 23, 30)
    const op = verbruikUit(stand({ percentage: 100, vragen_over: 0, reset: '' }))
    expect(opMelding(op, nacht)).toBe('Je hebt het budget voor vandaag bereikt. Vandaag om 01:00 kun je weer vragen stellen.')
    expect(opMelding(op, Date.UTC(2026, 0, 15, 22, 30)))
      .toBe('Je hebt het budget voor vandaag bereikt. Morgen om 01:00 kun je weer vragen stellen.')
    expect(vernieuwing(op, nacht)).toBe('vandaag om 01:00')
  })

  it('rekent ook zelf bij een oudere server die alleen "morgen" stuurt', () => {
    const oud = verbruikUit(stand({ reset: 'morgen' }))
    expect(vernieuwing(oud, Date.UTC(2026, 6, 15, 22, 30))).toBe('vandaag om 02:00')
  })
})

describe('totNieuweDag (#1463)', () => {
  it('wacht tot net na middernacht UTC', () => {
    const nu = Date.UTC(2026, 11, 8, 23, 0, 0)
    expect(totNieuweDag(nu)).toBe(60 * 60 * 1000 + 5000)
  })
})
