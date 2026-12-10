// Afbreken voor grafieken, één keer voor chat en rapport (#1503, #1516). Het rapport staat in een sandbox-frame zonder
// imports (CSP, scriptstring): reportHtml.js zet deze functies daarom als tekst in het rapport, met `${functie}`.
// Daarom is elke functie hier zelfstandig: geen verwijzing naar iets buiten haar eigen lichaam (ook niet naar elkaar;
// een andere functie komt binnen als argument), en gewone ES5, zodat de minifier er niets van buiten in zet.

// Tekst in regels van hoogstens n tekens, gebroken op spaties met <br>. Een woord dat alleen al langer is, staat heel op
// een eigen regel.
export function afbreken(s, n) {
  var r = []
  var c = ''
  String(s).split(' ').forEach(function (x) {
    if (c && (c + ' ' + x).length > n) {
      r.push(c)
      c = x
    } else c = c ? c + ' ' + x : x
  })
  if (c) r.push(c)
  return r.join('<br>')
}

// De namen op de y-as van liggende staven, afgebroken op n tekens met `breek` (afbreken): { tickvals, ticktext, regels }
// met regels het aantal regels van de langste naam, of null zonder liggende staaf. tickvals zijn de namen zelf, dus de
// tik en de hover houden de volledige naam.
export function liggendeNamen(data, breek, n) {
  var isObject = function (t) { return t !== null && typeof t === 'object' }
  if (!Array.isArray(data) || !data.some(function (t) { return isObject(t) && t.type === 'bar' && t.orientation === 'h' })) return null
  var namen = []
  data.forEach(function (t) {
    if (isObject(t) && Array.isArray(t.y)) {
      t.y.forEach(function (v) { if (typeof v === 'string' && namen.indexOf(v) < 0) namen.push(v) })
    }
  })
  var tekst = namen.map(function (v) { return breek(v, n) })
  var regels = Math.max.apply(null, [1].concat(tekst.map(function (v) { return v.split('<br>').length })))
  return { tickvals: namen, ticktext: tekst, regels: regels }
}

// De titel van een rapportgrafiek afgebroken voor een grafiek van `breedte` px (#1503), zoals titelOpBreedte
// (figureTitel.js) dat in de chat doet: { title, boven } met boven de bovenmarge die daarbij hoort. Plotly breekt een
// titel niet zelf af; op één regel liep hij in het rapport, de pdf en de Word-afbeelding rechts uit de figuur. Zonder
// tekst, met een <br> die er al staat (de telefoon breekt eerst zelf af) of op één regel: de titel zoals hij was.
// De ruimte per teken is die van figureTitel.js (0,56 em); de titel begint links van het plotvlak, dus de marges tellen af.
export function rapportTitel(layout, breedte, breek) {
  var titel = layout ? layout.title : undefined
  var object = titel !== null && typeof titel === 'object'
  var tekst = typeof titel === 'string' ? titel : object ? titel.text : undefined
  var marge = (layout && layout.margin) || {}
  var boven = typeof marge.t === 'number' ? marge.t : 48
  var zoals = { title: titel, boven: boven }
  if (typeof tekst !== 'string' || !tekst || /<br/i.test(tekst) || !(breedte > 0)) return zoals
  var basis = object ? titel : {}
  var grootte = basis.font && basis.font.size > 0 ? basis.font.size : 16
  var ruimte = breedte - (typeof marge.l === 'number' ? marge.l : 60) - (typeof marge.r === 'number' ? marge.r : 24)
  var gebroken = breek(tekst, Math.max(1, Math.floor(ruimte / (grootte * 0.56))))
  var regels = gebroken.split('<br>').length
  if (regels < 2) return zoals
  var nieuw = Object.assign({}, basis, { text: gebroken })
  var pad = basis.pad || {}
  // Zonder eigen plaats zet Plotly de eerste regel midden in de bovenmarge en lopen de volgende over het plotvlak:
  // vast aan de bovenkant, met de basislijn van de eerste regel waar hij stond (24 px, de helft van 48).
  if (basis.y == null || basis.y === 'auto') {
    Object.assign(nieuw, { yref: 'container', y: 1, yanchor: 'top', pad: Object.assign({}, pad, { t: 24 }) })
  } else if (basis.yanchor === 'top') {
    nieuw.pad = Object.assign({}, pad, { t: (pad.t || 0) + 0.7 * grootte })
  }
  return { title: nieuw, boven: boven + Math.round((regels - 1) * grootte * 1.3) }
}
