// @vitest-environment jsdom
// #1412: een afgedrukt dashboard van een breed venster kapte de grafieken rechts af. Chart.js zet de canvasbreedte
// inline in px (1350 px bij een venster van 1440 px) en herschaalde niets bij afdrukken; de pagina is ~718 px breed.
// De test zet nepgrafieken in Chart.instances met gemockte afmetingen van kaart en dashboard.
import { describe, it, expect, afterEach } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { Chart } from 'chart.js'
import { openUitklappenBijAfdrukken } from '../afdrukUitklap'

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
function dashboardMetGrafiek({ dashboardBreedte, kaartBreedte, padding = 16, w, h, binnen = true }) {
  const dashboard = document.createElement('div')
  if (binnen) dashboard.className = 'dashboard-content'
  const kaart = document.createElement('div')
  kaart.className = 'chart-card'
  const canvas = document.createElement('canvas')
  kaart.appendChild(canvas)
  dashboard.appendChild(kaart)
  document.body.appendChild(dashboard)
  maat(dashboard, dashboardBreedte)
  maat(kaart, kaartBreedte, padding)
  const scherm = { w, h }
  const chart = {
    canvas, width: w, height: h, aanroepen: [],
    resize(nw, nh) {
      this.aanroepen.push([nw, nh])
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

  it('luistert niet meer na het opruimen', () => {
    const { chart } = dashboardMetGrafiek({ dashboardBreedte: 1382, kaartBreedte: 1382, w: 1350, h: 400 })
    openUitklappenBijAfdrukken()()
    afdrukken()
    klaar()
    expect(chart.aanroepen).toEqual([])
  })

  it('houdt een canvas in de print-CSS binnen zijn kaart als vangnet, zonder zijn hoogte te laten meekrimpen', () => {
    const css = readFileSync(join(import.meta.dirname, '..', 'styles.css'), 'utf8')
    const print = css.slice(css.indexOf('@media print'))
    expect(print).toContain('.dashboard-content .chart-card canvas { max-width: 100% !important; object-fit: contain; }')
    expect(print).not.toMatch(/chart-card canvas \{[^}]*height: auto/)
  })
})
