import { Chart } from 'chart.js'
import { staafHoogte } from './components/dashboards/shared/chart-opts'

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
// (#1512). Zo'n grafiek is op papier hoogstens PRINT_MAX_GRAFIEK px hoog; in de korte afdruk is een grafiek van een
// kort blok hoogstens PRINT_KORT_MAX_GRAFIEK px (#1540), zodat zijn kaart met kop en noten op pagina 1 onder de
// printkop past: de grafiek van 16 mbo-sectoren (Arbeidsmarkt van een roc, 1276 px op het scherm) schoof anders naar
// pagina 2 en het bronblok naar pagina 3. Daarna heeft elke grafiek weer zijn schermmaat.
// - Een liggende staaf met namen op de as (categorieTicks in chart-opts.js) tekent Chart.js op papier opnieuw: op de
//   breedte van het papier passen langere namen op één regel, dus de rijen mogen lager en de letters houden hun
//   grootte. Chart.js geeft de as hoogstens de halve grafiek (min ~12 px voor streepje en ruimte); een teken van 13 px
//   is in Chromium 7,0-7,3 px breed (gemeten op de mbo-sectoren), dus 7,5 px per teken.
// - Past de grafiek dan nog niet, of is het een andere grafiek, dan krimpen het canvas en zijn houder als geheel, even
//   veel in breedte en hoogte (letters ook), zodat niets over elkaar loopt.
export const PRINT_MAX_GRAFIEK = 780
export const PRINT_KORT_MAX_GRAFIEK = 440
export const PRINT_TEKEN_PX = 7.5
const PRINT_ASRUIMTE = 12
// De waardeas onder de rijen.
const PRINT_ASHOOGTE = 40

export function printLabelBreedte(grafiekBreedte, schermBreedte) {
  return Math.max(schermBreedte, Math.floor((grafiekBreedte / 2 - PRINT_ASRUIMTE) / PRINT_TEKEN_PX))
}

function maxHoogte(canvas, dashboard) {
  const kort = dashboard.getAttribute('data-afdruk') !== AFDRUK_VOLLEDIG && canvas.closest('[data-afdruk-kort]')
  return kort ? PRINT_KORT_MAX_GRAFIEK : PRINT_MAX_GRAFIEK
}

// Op de nieuwe hoogte krijgt elke rij de ruimte voor de regels van de langste naam (staafHoogte); is dat minder dan
// de maximale hoogte, dan vult de grafiek die, zodat de staven niet onnodig dun worden.
function herschikNamen(chart, max) {
  const schermBreedte = chart.options?.scales?.y?.ticks?.labelBreedte
  const labels = chart.data?.labels
  if (chart.options?.indexAxis !== 'y' || !(schermBreedte > 0) || !labels?.length) return null
  const houder = chart.canvas.parentElement
  const terug = { chart, houder, hoogte: houder?.style.height ?? '' }
  const breedte = printLabelBreedte(chart.width, schermBreedte)
  const hoogte = Math.max(max, staafHoogte(labels, { perRij: 0, kader: PRINT_ASHOOGTE, minimum: 0, breedte }))
  chart.afdrukLabelBreedte = breedte
  if (houder) houder.style.height = `${hoogte}px`
  chart.resize(chart.width, hoogte)
  return terug
}

function verkleinHoog(chart, max) {
  if (!(chart.height > max)) return null
  const { canvas } = chart
  const houder = canvas.parentElement
  const terug = { chart, houder, hoogte: houder?.style.height ?? '' }
  const schaal = max / chart.height
  canvas.style.width = `${Math.floor(chart.width * schaal)}px`
  canvas.style.height = `${max}px`
  if (houder) houder.style.height = `${max}px`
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
      const max = maxHoogte(canvas, dashboard)
      const smaller = w > 0 && chart.width > w
      if (!smaller && !(chart.height > max)) continue
      // Een grafiek die nog beweegt (de opbouw na het laden, een muis die erover ging) zet Chart.js pas bij het
      // volgende beeld op zijn nieuwe maat, en dat beeld komt niet vóór de afdruk: het oude canvas stond dan uitgerekt
      // in zijn nieuwe kader. Stilgezet tekent Chart.js hem meteen op de nieuwe maat, af.
      chart.stop?.()
      if (smaller) {
        chart.resize(w, chart.height)
        geschaald.push(chart)
      }
      if (!(chart.height > max)) continue
      for (const stap of [herschikNamen, verkleinHoog]) {
        const terug = stap(chart, max)
        if (terug) verkleind.push(terug)
      }
    }
  }
  // Terug in omgekeerde volgorde: de houder krijgt zo de hoogte van vóór de eerste stap.
  const na = () => {
    for (const { chart, houder, hoogte } of [...verkleind].reverse()) {
      if (houder) houder.style.height = hoogte
      delete chart.afdrukLabelBreedte
    }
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
