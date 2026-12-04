import { Chart } from 'chart.js'

// Een dichte uitklap komt niet op papier (#973): de NSE-thema's van Opleidingen en de definities van de kengetallen
// bij de financiën vielen weg uit de afdruk. Een uitklap met `data-afdruk-open` gaat open zolang de browser afdrukt
// (de knop "Afdrukken of als pdf bewaren", maar ook Ctrl+P) en daarna weer dicht; wat de gebruiker zelf opende,
// blijft open. Alleen deze uitklappen: de waarden onder een grafiek staan al in de grafiek op papier.
export const AFDRUK_OPEN = '.dashboard-content details[data-afdruk-open]'

// De tekstbreedte van een A4 met 10 mm marge (190 mm bij 96 dpi). Chart.js zet de canvasbreedte inline in px en
// herschaalt niets bij afdrukken (#1412): een grafiek van een breed venster (1350 px bij 1440 px) liep rechts van de
// pagina af. Bij `beforeprint` is de pagina nog niet in printopmaak, dus de nieuwe breedte volgt uit de verhouding
// tussen deze breedte en die van het dashboard op het scherm.
export const PRINT_BREEDTE = 718

function inhoudsbreedte(el, win) {
  if (!el) return 0
  const stijl = win.getComputedStyle(el)
  return el.clientWidth - (parseFloat(stijl.paddingLeft) || 0) - (parseFloat(stijl.paddingRight) || 0)
}

// Elke Chart.js-grafiek in een dashboard krijgt bij afdrukken de breedte die hij op papier heeft (de kaart, verkleind
// met het dashboard naar paginabreedte; nooit breder dan de kaart) en houdt zijn schermhoogte; daarna weer zijn
// schermmaat. De hoogte krimpt niet mee (#1444): de letters blijven even groot, dus een lagere grafiek knipte de
// astitel af, liet labels over elkaar lopen en liet de kaart (vaste hoogte) half leeg. Een vangnet in de print-CSS
// (`max-width: 100%`) houdt het canvas binnen de kaart als dat niet lukt.
export function schaalGrafiekenBijAfdrukken(win = window, grafieken = () => Object.values(Chart.instances)) {
  let geschaald = []
  const voor = () => {
    geschaald = []
    for (const chart of grafieken()) {
      const canvas = chart?.canvas
      const dashboard = canvas?.closest?.('.dashboard-content')
      if (!dashboard) continue
      const kaart = inhoudsbreedte(canvas.closest('.chart-card') ?? canvas.parentElement, win)
      const breed = inhoudsbreedte(dashboard, win)
      const factor = breed > PRINT_BREEDTE ? PRINT_BREEDTE / breed : 1
      const w = Math.floor(Math.min(kaart, kaart * factor))
      if (!(w > 0) || !(chart.width > w)) continue
      chart.resize(w, chart.height)
      geschaald.push(chart)
    }
  }
  const na = () => {
    for (const chart of geschaald) chart.resize()
    geschaald = []
  }
  win.addEventListener('beforeprint', voor)
  win.addEventListener('afterprint', na)
  return () => {
    win.removeEventListener('beforeprint', voor)
    win.removeEventListener('afterprint', na)
  }
}

export function openUitklappenBijAfdrukken(win = window) {
  let geopend = []
  const voor = () => {
    geopend = [...win.document.querySelectorAll(AFDRUK_OPEN)].filter(d => !d.open)
    for (const d of geopend) d.open = true
  }
  const na = () => {
    for (const d of geopend) d.open = false
    geopend = []
  }
  win.addEventListener('beforeprint', voor)
  win.addEventListener('afterprint', na)
  const grafiekenWeg = schaalGrafiekenBijAfdrukken(win)
  return () => {
    win.removeEventListener('beforeprint', voor)
    win.removeEventListener('afterprint', na)
    grafiekenWeg()
  }
}
