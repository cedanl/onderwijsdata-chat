import { Chart } from 'chart.js'

// Een dichte uitklap komt niet op papier (#973): de NSE-thema's van Opleidingen en de definities van de kengetallen
// bij de financiën vielen weg uit de afdruk. Een uitklap met `data-afdruk-open` gaat open zolang de browser afdrukt
// (de knoppen "Afdrukken (kort)" en "Volledig afdrukken", maar ook Ctrl+P) en daarna weer dicht; wat de gebruiker zelf
// opende, blijft open. Alleen deze uitklappen: de waarden onder een grafiek staan al in de grafiek op papier.
export const AFDRUK_OPEN = '.dashboard-content details[data-afdruk-open]'

// Kort of volledig afdrukken (#1540, besluit K10c). Kort is de standaard van de print-CSS: zonder attribuut, dus ook
// met Ctrl+P, komen alleen de blokken met `data-afdruk-kort` op papier. "Volledig afdrukken" zet `data-afdruk="volledig"`
// op het dashboard en haalt het bij `afterprint` weer weg, of meteen als `print` een fout geeft: daarna is het scherm
// zoals het was.
export const AFDRUK_VOLLEDIG = 'volledig'

const dashboards = win => [...win.document.querySelectorAll('.dashboard-content')]

export function drukAf(win = window, { volledig = false } = {}) {
  const inhoud = dashboards(win)
  if (!volledig) {
    for (const el of inhoud) el.removeAttribute('data-afdruk')
    win.print()
    return
  }
  const opruimen = () => {
    for (const el of inhoud) el.removeAttribute('data-afdruk')
    win.removeEventListener('afterprint', opruimen)
  }
  for (const el of inhoud) el.setAttribute('data-afdruk', AFDRUK_VOLLEDIG)
  win.addEventListener('afterprint', opruimen)
  try {
    win.print()
  } catch (fout) {
    opruimen()
    throw fout
  }
}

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
// In de korte afdruk (#1540) staan de grafiekkaarten van een blok `naast` (shell.jsx, Kort) twee aan twee, in een
// dashboard op 90%: elk de helft van de paginabreedte (in px van het verkleinde dashboard) min de kolomruimte, en
// daarbinnen de rand en de binnenruimte van de kaart op papier (styles.css, @media print: `zoom: .9`,
// `column-gap: 8px`, `.chart-card { padding: 12px }` met 1 px rand).
export const PRINT_KORT_ZOOM = 0.9
export const PRINT_KOLOMRUIMTE = 8
export const PRINT_KAARTRAND = 2 * 12 + 2 * 1
export const PRINT_HALVE_KAART = Math.floor((PRINT_BREEDTE / PRINT_KORT_ZOOM - PRINT_KOLOMRUIMTE) / 2) - PRINT_KAARTRAND

function naastElkaar(canvas, dashboard) {
  return Boolean(canvas.closest('.db-kort--naast')) && dashboard.getAttribute('data-afdruk') !== AFDRUK_VOLLEDIG
}

// Een canvas is op papier één blok: een grafiek hoger dan wat er onder de kop van een pagina past (de marktpositie
// van een grote hogeschool, de sectoren van een roc) schoof de browser naar de volgende pagina, weg van zijn kop
// (#1512). Zo'n grafiek gaat op papier als geheel naar deze hoogte: het canvas en zijn houder krimpen even veel in
// breedte en hoogte (letters ook), zodat niets over elkaar loopt; daarna weer zijn schermmaat.
export const PRINT_MAX_GRAFIEK = 780

function verkleinHoog(chart) {
  if (!(chart.height > PRINT_MAX_GRAFIEK)) return null
  const { canvas } = chart
  const houder = canvas.parentElement
  const terug = { chart, houder, hoogte: houder?.style.height ?? '' }
  const schaal = PRINT_MAX_GRAFIEK / chart.height
  canvas.style.width = `${Math.floor(chart.width * schaal)}px`
  canvas.style.height = `${PRINT_MAX_GRAFIEK}px`
  if (houder) houder.style.height = `${PRINT_MAX_GRAFIEK}px`
  return terug
}

export function schaalGrafiekenBijAfdrukken(win = window, grafieken = () => Object.values(Chart.instances)) {
  let geschaald = []
  let verkleind = []
  const voor = () => {
    geschaald = []
    verkleind = []
    for (const chart of grafieken()) {
      const canvas = chart?.canvas
      const dashboard = canvas?.closest?.('.dashboard-content')
      if (!dashboard) continue
      const kaart = inhoudsbreedte(canvas.closest('.chart-card') ?? canvas.parentElement, win)
      const breed = inhoudsbreedte(dashboard, win)
      const factor = breed > PRINT_BREEDTE ? PRINT_BREEDTE / breed : 1
      const papier = naastElkaar(canvas, dashboard) ? PRINT_HALVE_KAART : kaart * factor
      const w = Math.floor(Math.min(kaart, papier))
      if (w > 0 && chart.width > w) {
        chart.resize(w, chart.height)
        geschaald.push(chart)
      }
      const terug = verkleinHoog(chart)
      if (terug) verkleind.push(terug)
    }
  }
  const na = () => {
    for (const { houder, hoogte } of verkleind) if (houder) houder.style.height = hoogte
    for (const chart of new Set([...geschaald, ...verkleind.map(v => v.chart)])) chart.resize()
    geschaald = []
    verkleind = []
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
