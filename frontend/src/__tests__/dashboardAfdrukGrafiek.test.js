// @vitest-environment jsdom
// #1412: een afgedrukt dashboard van een breed venster kapte de grafieken rechts af. Chart.js zet de canvasbreedte
// inline in px (1350 px bij een venster van 1440 px) en herschaalde niets bij afdrukken; de pagina is ~718 px breed.
// De test zet nepgrafieken in Chart.instances met gemockte afmetingen van kaart en dashboard.
import { describe, it, expect, afterEach } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { Chart } from 'chart.js'
import {
  openUitklappenBijAfdrukken, printLabelBreedte, PRINT_HALVE_KAART, PRINT_KORT_MAX_GRAFIEK, PRINT_MAX_GRAFIEK,
} from '../afdrukUitklap'
import { categorieTicks, labelRegels, staafHoogte, LABEL_BREEDTE } from '../components/dashboards/shared/chart-opts'

// De tekstbreedte van A4 met 10 mm marge, in px.
const A4_TEKST = 718

let ruimOp = []
afterEach(() => {
  for (const f of ruimOp) f()
  ruimOp = []
})

function maat(el, breedte, padding = 0) {
  Object.defineProperty(el, 'clientWidth', { configurable: true, value: breedte })
  el.style.paddingLeft = `${padding}px`
  el.style.paddingRight = `${padding}px`
}

// Een dashboard met één kaart en een nepgrafiek die bijhoudt hoe hij geschaald wordt, zoals Chart.js zelf.
// `naast`: de kaart staat in een blok `naast` (Kort in shell.jsx, #1540); `kort`: in een kort blok; `volledig`: het
// dashboard drukt volledig af; `labels`: een liggende staaf met namen op de as (categorieTicks).
function dashboardMetGrafiek({
  dashboardBreedte, kaartBreedte, padding = 16, w, h, binnen = true, naast = false, kort = naast, volledig = false, labels,
}) {
  const dashboard = document.createElement('div')
  if (binnen) dashboard.className = 'dashboard-content'
  if (volledig) dashboard.setAttribute('data-afdruk', 'volledig')
  const kaart = document.createElement('div')
  kaart.className = 'chart-card'
  const canvas = document.createElement('canvas')
  kaart.appendChild(canvas)
  const blok = document.createElement('div')
  if (naast) blok.className = 'db-kort db-kort--naast'
  if (kort) blok.setAttribute('data-afdruk-kort', '')
  blok.appendChild(kaart)
  dashboard.appendChild(blok)
  document.body.appendChild(dashboard)
  maat(dashboard, dashboardBreedte)
  maat(kaart, kaartBreedte, padding)
  const scherm = { w, h }
  const chart = {
    canvas, width: w, height: h, aanroepen: [], volgorde: [],
    stop() { this.volgorde.push('stop') },
    ...(labels && { data: { labels }, options: { indexAxis: 'y', scales: { y: { ticks: categorieTicks('#000') } } } }),
    resize(nw, nh) {
      this.aanroepen.push([nw, nh])
      this.volgorde.push('resize')
      this.width = nw ?? scherm.w
      this.height = nh ?? scherm.h
    },
  }
  const id = `nep-${Math.random()}`
  Chart.instances[id] = chart
  ruimOp.push(() => { delete Chart.instances[id]; dashboard.remove() })
  return { chart, kaartInhoud: kaartBreedte - 2 * padding }
}

const afdrukken = () => window.dispatchEvent(new Event('beforeprint'))
const klaar = () => window.dispatchEvent(new Event('afterprint'))

describe('grafieken op paginabreedte bij afdrukken (#1412)', () => {
  // #1444: de hoogte kromp mee (240 px werd 124 px) terwijl de letters even groot bleven: de astitel viel weg en de
  // labels liepen over elkaar. Alleen de breedte gaat naar de pagina, de hoogte blijft die van het scherm.
  it('schaalt een brede grafiek naar de paginabreedte, binnen zijn kaart, met zijn schermhoogte', () => {
    const { chart, kaartInhoud } = dashboardMetGrafiek({ dashboardBreedte: 1382, kaartBreedte: 1382, w: 1350, h: 400 })
    const weg = openUitklappenBijAfdrukken()
    ruimOp.push(weg)

    afdrukken()
    expect(chart.width).toBeLessThanOrEqual(kaartInhoud)
    expect(chart.width).toBeLessThanOrEqual(A4_TEKST)
    expect(chart.height).toBe(400)

    klaar()
    expect(chart.aanroepen.at(-1)).toEqual([undefined, undefined])
    expect([chart.width, chart.height]).toEqual([1350, 400])
  })

  it('houdt de schermhoogte van elke grafiek (240 blijft 240, 220 blijft 220)', () => {
    const a = dashboardMetGrafiek({ dashboardBreedte: 1382, kaartBreedte: 680, w: 640, h: 240 })
    const b = dashboardMetGrafiek({ dashboardBreedte: 1382, kaartBreedte: 1382, w: 1350, h: 220 })
    ruimOp.push(openUitklappenBijAfdrukken())
    afdrukken()
    expect([a.chart.height, b.chart.height]).toEqual([240, 220])
    expect(a.chart.width).toBeLessThan(640)
    expect(b.chart.width).toBeLessThanOrEqual(A4_TEKST)
    klaar()
    expect([a.chart.width, a.chart.height, b.chart.width, b.chart.height]).toEqual([640, 240, 1350, 220])
  })

  it('maakt een grafiek nooit breder dan de inhoud van zijn kaart', () => {
    const { chart, kaartInhoud } = dashboardMetGrafiek({ dashboardBreedte: 700, kaartBreedte: 500, w: 600, h: 300 })
    ruimOp.push(openUitklappenBijAfdrukken())
    afdrukken()
    expect(chart.width).toBeLessThanOrEqual(kaartInhoud)
    klaar()
  })

  it('laat een grafiek die al past en een grafiek buiten een dashboard ongemoeid', () => {
    const past = dashboardMetGrafiek({ dashboardBreedte: 700, kaartBreedte: 700, w: 300, h: 200 })
    const buiten = dashboardMetGrafiek({ dashboardBreedte: 1400, kaartBreedte: 1400, w: 1350, h: 400, binnen: false })
    ruimOp.push(openUitklappenBijAfdrukken())
    afdrukken()
    klaar()
    expect(past.chart.aanroepen).toEqual([])
    expect(buiten.chart.aanroepen).toEqual([])
  })

  // Chart.js stelt de nieuwe maat van een grafiek die nog beweegt uit tot het volgende beeld, en dat komt niet vóór de
  // afdruk; stilgezet tekent hij meteen. Een grafiek die al past, blijft bewegen.
  it('zet een grafiek eerst stil en schaalt hem dan; een grafiek die al past, blijft ongemoeid', () => {
    const breed = dashboardMetGrafiek({ dashboardBreedte: 1382, kaartBreedte: 1382, w: 1350, h: 400 })
    const past = dashboardMetGrafiek({ dashboardBreedte: 700, kaartBreedte: 700, w: 300, h: 200 })
    ruimOp.push(openUitklappenBijAfdrukken())
    afdrukken()
    expect(breed.chart.volgorde).toEqual(['stop', 'resize'])
    expect(past.chart.volgorde).toEqual([])
    klaar()
  })

  it('luistert niet meer na het opruimen', () => {
    const { chart } = dashboardMetGrafiek({ dashboardBreedte: 1382, kaartBreedte: 1382, w: 1350, h: 400 })
    openUitklappenBijAfdrukken()()
    afdrukken()
    klaar()
    expect(chart.aanroepen).toEqual([])
  })

  // #1540: in de korte afdruk staan de trendgrafieken van Mijn instelling twee aan twee, in een dashboard op 90%.
  it('tekent een grafiek van een blok naast in de korte afdruk op de halve paginabreedte, met zijn schermhoogte', () => {
    // (718 / 0,9 - 8) / 2, naar beneden afgerond, min (2 x 12 padding + 2 x 1 rand) = 368 px in het verkleinde dashboard.
    expect(PRINT_HALVE_KAART).toBe(368)
    const kort = dashboardMetGrafiek({ dashboardBreedte: 1382, kaartBreedte: 1382, w: 1350, h: 240, naast: true })
    ruimOp.push(openUitklappenBijAfdrukken())
    afdrukken()
    expect([kort.chart.width, kort.chart.height]).toEqual([368, 240])
    klaar()
    expect([kort.chart.width, kort.chart.height]).toEqual([1350, 240])
  })

  it('in de volledige afdruk krijgt dezelfde grafiek de hele paginabreedte, zoals voorheen', () => {
    const vol = dashboardMetGrafiek({ dashboardBreedte: 1382, kaartBreedte: 1382, w: 1350, h: 240, naast: true, volledig: true })
    ruimOp.push(openUitklappenBijAfdrukken())
    afdrukken()
    expect(vol.chart.width).toBeGreaterThan(PRINT_HALVE_KAART)
    expect(vol.chart.width).toBeLessThanOrEqual(A4_TEKST)
    klaar()
  })

  // #1512: een canvas hoger dan wat onder een kop op een pagina past, schoof naar de volgende pagina, weg van zijn kop.
  it('verkleint een grafiek hoger dan een pagina als geheel tot PRINT_MAX_GRAFIEK, en zet hem daarna terug', () => {
    const hoog = dashboardMetGrafiek({ dashboardBreedte: 700, kaartBreedte: 700, w: 600, h: 1200 })
    const canvas = hoog.chart.canvas
    const houder = canvas.parentElement
    houder.style.height = '1200px'
    ruimOp.push(openUitklappenBijAfdrukken())
    afdrukken()
    expect(canvas.style.height).toBe(`${PRINT_MAX_GRAFIEK}px`)
    // Breedte en hoogte krimpen even veel: niets loopt over elkaar.
    expect(canvas.style.width).toBe(`${Math.floor((600 * PRINT_MAX_GRAFIEK) / 1200)}px`)
    expect(houder.style.height).toBe(`${PRINT_MAX_GRAFIEK}px`)
    klaar()
    expect(houder.style.height).toBe('1200px')
    expect(hoog.chart.aanroepen.at(-1)).toEqual([undefined, undefined])
  })

  it('houdt een canvas in de print-CSS binnen zijn kaart als vangnet, zonder zijn hoogte te laten meekrimpen', () => {
    const css = readFileSync(join(import.meta.dirname, '..', 'styles.css'), 'utf8')
    const print = css.slice(css.indexOf('@media print'))
    expect(print).toContain('.dashboard-content .chart-card canvas { max-width: 100% !important; }')
    expect(print).not.toMatch(/chart-card canvas \{[^}]*height: auto/)
  })

  // #1540: de 16 mbo-sectoren van een roc. Op het scherm breekt de langste naam over vier regels (1276 px); op papier
  // past hij op één regel en tekent Chart.js de grafiek opnieuw, lager, met letters van schermgrootte.
  const MBO_SECTOREN = [
    'Zorg en welzijn', 'Economie en administratie', 'Veiligheid en sport', 'Techniek en procesindustrie', 'Entree',
    'Mobiliteit en voertuigen', 'Bouw en infra', 'Informatie en communicatietechnologie', 'Uiterlijke verzorging',
    'Handel en ondernemerschap', 'Horeca en bakkerij', 'Afbouw, hout en onderhoud', 'Media en vormgeving',
    'Ambacht, laboratorium en gezondheidstechniek', 'Transport, scheepvaart en logistiek', 'Toerisme en recreatie',
  ]
  const schermHoogte = staafHoogte(MBO_SECTOREN, { perRij: 50, kader: 60, minimum: 200 })

  it('breekt de namen op papier af op de breedte van de grafiek, nooit smaller dan op het scherm', () => {
    expect(schermHoogte).toBe(1276)
    // Een grafiek over de hele breedte van A4 (692 px in de kaart): de langste mbo-sector (44 tekens) op één regel.
    expect(printLabelBreedte(692, LABEL_BREEDTE)).toBe(44)
    expect(labelRegels('Ambacht, laboratorium en gezondheidstechniek', printLabelBreedte(692, LABEL_BREEDTE)))
      .toBe('Ambacht, laboratorium en gezondheidstechniek')
    expect(printLabelBreedte(200, LABEL_BREEDTE)).toBe(LABEL_BREEDTE)
    // De as van categorieTicks volgt de breedte die afdrukUitklap.js op de grafiek zet, en anders die van het scherm.
    const { callback, labelBreedte } = categorieTicks('#000')
    expect(labelBreedte).toBe(LABEL_BREEDTE)
    const as = afdruk => ({ getLabelForValue: () => 'Ambacht, laboratorium en gezondheidstechniek', chart: { afdrukLabelBreedte: afdruk } })
    expect(callback.call(as(undefined), 0)).toEqual(['Ambacht,', 'laboratorium en', 'gezondheidstechni-', 'ek'])
    expect(callback.call(as(44), 0)).toBe('Ambacht, laboratorium en gezondheidstechniek')
  })

  it('tekent de sectoren van een roc in de korte afdruk opnieuw op hoogstens PRINT_KORT_MAX_GRAFIEK, en zet ze daarna terug', () => {
    const roc = dashboardMetGrafiek({ dashboardBreedte: 1382, kaartBreedte: 1382, w: 1350, h: schermHoogte, kort: true, labels: MBO_SECTOREN })
    const { chart } = roc
    const houder = chart.canvas.parentElement
    houder.style.height = `${schermHoogte}px`
    ruimOp.push(openUitklappenBijAfdrukken())
    afdrukken()
    expect(chart.afdrukLabelBreedte).toBe(printLabelBreedte(chart.width, LABEL_BREEDTE))
    // 16 rijen van één regel (25 px) en de waardeas: 440 px, precies het maximum.
    expect(chart.height).toBe(PRINT_KORT_MAX_GRAFIEK)
    expect(chart.aanroepen.at(-1)).toEqual([chart.width, PRINT_KORT_MAX_GRAFIEK])
    expect(houder.style.height).toBe(`${PRINT_KORT_MAX_GRAFIEK}px`)
    // Opnieuw getekend, niet als plaatje verkleind: geen inline maat van verkleinHoog.
    expect(chart.canvas.style.height).toBe('')
    klaar()
    expect(chart.afdrukLabelBreedte).toBeUndefined()
    expect(houder.style.height).toBe(`${schermHoogte}px`)
    expect(chart.aanroepen.at(-1)).toEqual([undefined, undefined])
    expect([chart.width, chart.height]).toEqual([1350, schermHoogte])
  })

  it('in de volledige afdruk krijgt dezelfde grafiek PRINT_MAX_GRAFIEK, ook opnieuw getekend', () => {
    const { chart } = dashboardMetGrafiek({ dashboardBreedte: 1382, kaartBreedte: 1382, w: 1350, h: schermHoogte, kort: true, volledig: true, labels: MBO_SECTOREN })
    ruimOp.push(openUitklappenBijAfdrukken())
    afdrukken()
    expect(chart.height).toBe(PRINT_MAX_GRAFIEK)
    expect(chart.afdrukLabelBreedte).toBeGreaterThan(LABEL_BREEDTE)
    expect(chart.canvas.style.height).toBe('')
    klaar()
    expect(chart.afdrukLabelBreedte).toBeUndefined()
  })

  it('laat een grafiek buiten een kort blok in de korte afdruk op PRINT_MAX_GRAFIEK', () => {
    const { chart } = dashboardMetGrafiek({ dashboardBreedte: 1382, kaartBreedte: 1382, w: 1350, h: schermHoogte, labels: MBO_SECTOREN })
    ruimOp.push(openUitklappenBijAfdrukken())
    afdrukken()
    expect(chart.height).toBe(PRINT_MAX_GRAFIEK)
    klaar()
  })

  it('verkleint een staaf met te veel rijen na het opnieuw tekenen alsnog als geheel, en zet de houder terug', () => {
    const veel = Array.from({ length: 40 }, (_, i) => `Sector ${i}`)
    const { chart } = dashboardMetGrafiek({ dashboardBreedte: 1382, kaartBreedte: 1382, w: 1350, h: 2060, kort: true, labels: veel })
    const houder = chart.canvas.parentElement
    houder.style.height = '2060px'
    ruimOp.push(openUitklappenBijAfdrukken())
    afdrukken()
    // 40 rijen van 25 px en de waardeas: 1040 px, opnieuw getekend en daarna als geheel naar 440 px.
    expect(chart.aanroepen.at(-1)).toEqual([chart.width, 1040])
    expect(chart.canvas.style.height).toBe(`${PRINT_KORT_MAX_GRAFIEK}px`)
    expect(chart.canvas.style.width).toBe(`${Math.floor((chart.width * PRINT_KORT_MAX_GRAFIEK) / 1040)}px`)
    expect(houder.style.height).toBe(`${PRINT_KORT_MAX_GRAFIEK}px`)
    klaar()
    expect(houder.style.height).toBe('2060px')
    expect(chart.afdrukLabelBreedte).toBeUndefined()
  })
})
