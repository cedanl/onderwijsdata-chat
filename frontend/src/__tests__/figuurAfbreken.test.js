// Afbreken voor chat en rapport uit één bron (#1503, #1516). Het rapport neemt de functies als tekst over, dus elke
// functie moet ook buiten deze module werken: hier opnieuw gemaakt uit haar eigen tekst, zonder de module eromheen.
import { describe, it, expect } from 'vitest'
import { afbreken, liggendeNamen, rapportTitel } from '../figuurAfbreken'
import { meerLijnenZonderLabels } from '../figureLayout'
import { PRINT_BREEDTE } from '../reportHtml'

const losVanModule = f => new Function(`return (${f})`)()

describe('afbreken', () => {
  it('breekt op spaties in regels van hoogstens n tekens; een te lang woord staat heel', () => {
    expect(afbreken('HAN University of Applied Sciences', 24)).toBe('HAN University of<br>Applied Sciences')
    expect(afbreken('Avans', 24)).toBe('Avans')
    expect(afbreken('Beroepsonderwijsinstelling Noord', 10)).toBe('Beroepsonderwijsinstelling<br>Noord')
  })
})

describe('liggendeNamen', () => {
  const staven = [{ type: 'bar', orientation: 'h', x: [1, 2], y: ['HAN University of Applied Sciences', 'Avans'] }]

  it('breekt de namen van liggende staven af en houdt de volle naam als tickval', () => {
    expect(liggendeNamen(staven, afbreken, 24)).toEqual({
      tickvals: ['HAN University of Applied Sciences', 'Avans'],
      ticktext: ['HAN University of<br>Applied Sciences', 'Avans'],
      regels: 2,
    })
  })

  it('geeft null zonder liggende staaf', () => {
    expect(liggendeNamen([{ type: 'bar', x: ['a'], y: [1] }], afbreken, 24)).toBeNull()
    expect(liggendeNamen(undefined, afbreken, 24)).toBeNull()
  })
})

describe('rapportTitel (#1503)', () => {
  const LANG = 'Landelijk: mbo-studenten zonder diploma die een jaar later niet meer in het onderwijs staan (% van alle mbo-studenten in het basisjaar)'
  const layout = (title, margin = { t: 48, r: 24, b: 48, l: 60 }) => ({ title, margin })
  // De tekens die op een regel passen: breedte min de marges, gedeeld door 0,56 em van 16 px.
  const perRegel = breedte => Math.floor((breedte - 84) / (16 * 0.56))

  it('breekt een lange titel af voor de Word-breedte, met de bovenmarge per extra regel', () => {
    const { title, boven } = rapportTitel(layout({ text: LANG, font: { size: 16, color: '#222' } }), PRINT_BREEDTE, afbreken)
    const regels = title.text.split('<br>')
    expect(regels.length).toBeGreaterThan(1)
    for (const r of regels) expect(r.length).toBeLessThanOrEqual(perRegel(PRINT_BREEDTE))
    expect(regels.join(' ')).toBe(LANG)
    expect(title).toMatchObject({ font: { size: 16, color: '#222' }, yref: 'container', y: 1, yanchor: 'top', pad: { t: 24 } })
    expect(boven).toBe(48 + Math.round((regels.length - 1) * 16 * 1.3))
  })

  it('breekt op 1400 px (grafiek 940 px) in minder regels dan op 680 px', () => {
    const smal = rapportTitel(layout({ text: LANG }), PRINT_BREEDTE, afbreken).title.text.split('<br>').length
    const breed = rapportTitel(layout({ text: LANG }), 940, afbreken).title.text.split('<br>').length
    expect(breed).toBeGreaterThan(1)
    expect(breed).toBeLessThan(smal)
  })

  it('schuift een titel met eigen plaats bovenaan een kaphoogte omlaag', () => {
    const { title } = rapportTitel(layout({ text: LANG, yref: 'container', yanchor: 'top', y: 0.98, pad: { t: 2 } }), PRINT_BREEDTE, afbreken)
    expect(title).toMatchObject({ y: 0.98, yanchor: 'top', pad: { t: 2 + 0.7 * 16 } })
  })

  it('laat een titel die past, een titel met <br>, geen titel en een onbekende breedte zoals ze waren', () => {
    const kort = layout({ text: 'Instroom per jaar' })
    expect(rapportTitel(kort, PRINT_BREEDTE, afbreken)).toEqual({ title: kort.title, boven: 48 })
    const metBr = layout({ text: `${LANG.slice(0, 60)}<br>${LANG.slice(60)}` })
    expect(rapportTitel(metBr, PRINT_BREEDTE, afbreken).title).toBe(metBr.title)
    expect(rapportTitel(layout(undefined), PRINT_BREEDTE, afbreken)).toEqual({ title: undefined, boven: 48 })
    expect(rapportTitel(layout({ text: LANG }), 0, afbreken).title.text).toBe(LANG)
  })

  it('breekt ook een titel die een string is', () => {
    expect(rapportTitel(layout(LANG), PRINT_BREEDTE, afbreken).title.text).toContain('<br>')
  })
})

describe('als tekst in het rapport (sandbox zonder imports)', () => {
  it('werkt elke functie ook opnieuw gemaakt uit haar eigen tekst', () => {
    const wr = losVanModule(afbreken)
    expect(wr('HAN University of Applied Sciences', 24)).toBe(afbreken('HAN University of Applied Sciences', 24))
    const staven = [{ type: 'bar', orientation: 'h', x: [1], y: ['HAN University of Applied Sciences'] }]
    expect(losVanModule(liggendeNamen)(staven, wr, 24)).toEqual(liggendeNamen(staven, afbreken, 24))
    const l = { title: { text: 'Een titel die veel te lang is voor een smalle grafiek van driehonderd pixels breed' }, margin: { t: 48 } }
    expect(losVanModule(rapportTitel)(l, 300, wr)).toEqual(rapportTitel(l, 300, afbreken))
    const lijnen = [1, 2].map(i => ({ type: 'scatter', mode: 'lines+text', y: [i], text: [String(i)] }))
    expect(losVanModule(meerLijnenZonderLabels)(lijnen)).toEqual(meerLijnenZonderLabels(lijnen))
  })
})

describe('meerLijnenZonderLabels (#1504)', () => {
  const lijn = (mode, extra = {}) => ({ type: 'scatter', mode, x: [1, 2], y: [1, 2], text: ['1', '2'], ...extra })

  it('haalt bij meer dan één lijn met labels de tekst uit de mode, en houdt text voor de hover', () => {
    const data = [lijn('lines+markers+text'), lijn('lines+text'), { type: 'bar', x: [1], y: [1] }]
    const uit = meerLijnenZonderLabels(data)
    expect(uit.map(t => t.mode)).toEqual(['lines+markers', 'lines', undefined])
    expect(uit[0].text).toEqual(['1', '2'])
    expect(uit[2]).toBe(data[2])
    expect(data[0].mode).toBe('lines+markers+text')
  })

  it('laat één lijn met labels, en lijnen zonder labels, zoals ze zijn', () => {
    const een = [lijn('lines+markers+text'), lijn('lines')]
    expect(meerLijnenZonderLabels(een)).toBe(een)
    const punten = [lijn('markers+text'), lijn('markers+text')]
    expect(meerLijnenZonderLabels(punten)).toBe(punten)
  })
})
