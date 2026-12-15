import { figureHeightOfJson, meerLijnenZonderLabels } from './figureLayout'
import { afbreken, liggendeNamen, rapportTitel } from './figuurAfbreken'
import { zonderDubbeleTitel } from './figureKop'
import { figuurNotenJson, metBronregelJson, scheidNootJson } from './figuurNoot'
import { scriptSafe } from './scriptSafe'
import { plotlyScript } from './plotlyBron'
import { DARK_FIGURE_JS } from './darkFigure'
import { veiligeBronUrl } from './bronLink'
import { manifestRegels } from './manifestRegels'
import { NPULS, NPULS_LETTER, NPULS_LOGO_SVG, NPULS_PRODUCTNAAM } from './npulsHuisstijl'
import { PRODUCTNAAM } from './constants'
import { figuurBeschrijving } from './figuurBeschrijving'
import { leesFiguur } from './figuurJson'
import { KORT, VOLGORDE, vormVan } from './rapportvorm'

export function escapeHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

// De conclusie is Markdown van het model, al ge-escapet (escapeHtml vóór mdToHtml): hier komt geen tag van het model
// binnen. Een kleine blokparser per regel (#1075): koppen, pipetabellen, genummerde en gewone opsommingen en alinea's,
// zoals de Word-export ze ook kent (tools/rapport_docx). Koppen in de conclusie vallen onder de sectiekop (h2), dus
// allemaal h3: één h1 per rapport (#424). Binnen een blok wordt **vet** <strong>; een regelovergang in een alinea <br>.
const MD_KOP = /^#{1,3} (.+)$/
const MD_GENUMMERD = /^\s*\d+[.)] (.+)$/
const MD_PUNT = /^\s*[-*] (.+)$/
// Dezelfde regel als _SCHEIDING in tools/rapport_docx/uit_html.py.
const MD_SCHEIDING = /^\|(\s*:?-+:?\s*\|)+$/

const mdInline = tekst => tekst.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
const isPipe = regel => regel.startsWith('|') && regel.endsWith('|') && regel.length > 1
const mdCellen = regel => regel.slice(1, -1).split('|').map(c => c.trim())

function mdUitlijning(scheiding) {
  return mdCellen(scheiding).map(c => {
    const links = c.startsWith(':')
    const rechts = c.endsWith(':')
    if (links && rechts) return 'center'
    if (rechts) return 'right'
    if (links) return 'left'
    return ''
  })
}

// Een rij krijgt de breedte van de kop, net als _tabel in uit_html.py: te kort aangevuld, te lang afgekapt.
function mdTabel(regels) {
  const kop = mdCellen(regels[0])
  const uitlijning = mdUitlijning(regels[1])
  const cel = (tag, tekst, i) => {
    const stijl = uitlijning[i] ? ` style="text-align:${uitlijning[i]}"` : ''
    return `<${tag}${stijl}>${mdInline(tekst)}</${tag}>`
  }
  const rij = (tag, cellen) => `<tr>${kop.map((_, i) => cel(tag, cellen[i] ?? '', i)).join('')}</tr>`
  const body = regels.slice(2).map(r => rij('td', mdCellen(r))).join('')
  return `<div class="tabel-scroll"><table><thead>${rij('th', kop)}</thead>${body ? `<tbody>${body}</tbody>` : ''}</table></div>`
}

function mdToHtml(src) {
  const regels = String(src).replace(/\r\n?/g, '\n').split('\n')
  const blokken = []
  let alinea = []
  const sluitAlinea = () => {
    if (alinea.length) blokken.push(`<p>${alinea.map(mdInline).join('<br>')}</p>`)
    alinea = []
  }
  const lijst = (patroon, tag, i) => {
    const items = []
    while (i < regels.length && patroon.test(regels[i])) items.push(regels[i++].match(patroon)[1].trim())
    blokken.push(`<${tag}>${items.map(it => `<li>${mdInline(it)}</li>`).join('')}</${tag}>`)
    return i
  }
  let i = 0
  while (i < regels.length) {
    const regel = regels[i].trim()
    if (isPipe(regel) && MD_SCHEIDING.test((regels[i + 1] || '').trim())) {
      let eind = i + 2
      while (eind < regels.length && isPipe(regels[eind].trim())) eind++
      sluitAlinea()
      blokken.push(mdTabel(regels.slice(i, eind).map(r => r.trim())))
      i = eind
    } else if (MD_KOP.test(regel)) {
      sluitAlinea()
      blokken.push(`<h3>${mdInline(regel.match(MD_KOP)[1])}</h3>`)
      i++
    } else if (MD_GENUMMERD.test(regels[i])) {
      sluitAlinea()
      i = lijst(MD_GENUMMERD, 'ol', i)
    } else if (MD_PUNT.test(regels[i])) {
      sluitAlinea()
      i = lijst(MD_PUNT, 'ul', i)
    } else {
      if (regel) alinea.push(regel)
      else sluitAlinea()
      i++
    }
  }
  sluitAlinea()
  return blokken.join('')
}

// Een tabel uit het gesprek (#1535): kop en rijen zoals de server ze in de chat schreef en controleerde, cel voor cel
// letterlijk (ge-escapet, geen Markdown); een rij krijgt de breedte van de kop, zoals mdTabel.
const tekstcellen = cellen => (Array.isArray(cellen) ? cellen.map(c => String(c ?? '')) : [])

function chattabelHtml(t, i) {
  const kop = tekstcellen(t.kop)
  const rijen = (Array.isArray(t.rijen) ? t.rijen : []).map(tekstcellen)
  const rij = (tag, cellen) => `<tr>${kop.map((_, k) => `<${tag}>${escapeHtml(cellen[k] ?? '')}</${tag}>`).join('')}</tr>`
  const body = rijen.map(r => rij('td', r)).join('')
  return `<div class="tab">
       <h3 class="vis-title tab-title">${escapeHtml(t.titel || `Tabel ${i + 1}`)}</h3>
       <div class="tabel-scroll prose"><table><thead>${rij('th', kop)}</thead>${body ? `<tbody>${body}</tbody>` : ''}</table></div>
       ${t.bron ? `<p class="vis-bron tab-bron">Bron: ${escapeHtml(t.bron)}</p>` : ''}
       ${t.toelichting ? `<p class="vis-note tab-note">${escapeHtml(t.toelichting)}</p>` : ''}
     </div>`
}

function bullets(items) {
  return items.map(item => `<li>${escapeHtml(item)}</li>`).join('')
}

// De bronregel onder een grafiek (#569): bron, titel, dataset-ID, periode en status uit code, met de link
// naar de open-databron. Zonder herleidbare bron zegt de regel dat, en gokt niet. Alleen een http(s)-adres
// wordt een link (bronLink.js): de regel komt uit de store en de catalogus, maar wat in een spec staat is tekst.
function bronregelHtml(bron) {
  if (!bron || !bron.tekst) return '<p class="vis-bron">Bron niet vastgesteld</p>'
  const url = veiligeBronUrl(bron.url)
  const link = url
    ? ` · <a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">Bekijk de bron${bron.bron ? ` bij ${escapeHtml(bron.bron)}` : ''}</a>`
    : ''
  return `<p class="vis-bron">Bron: ${escapeHtml(bron.tekst)}${link}</p>`
}

// De donkere regels, één keer. De themakeuze van de app wint van de OS-voorkeur (#568), zoals styles.css dat
// voor de app doet: de viewer zet `dark` of `light` op <html> (reportThema.js), zonder klasse (modus 'systeem',
// de download, een ouder rapport in een oudere viewer) volgt het rapport prefers-color-scheme.
const DARK_RULES = [
  ['body', 'color:#F9FAFB;background:#111827'],
  ['.header', 'background:#1F2937;border-bottom-color:#374151'],
  ['.header h1', 'color:#F9FAFB'],
  // Het blauw, groen en rood van het lichte thema halen op de donkere kaart geen 3:1; deze tinten wel 4,5:1.
  ['.header-label', 'color:#93C5FD'],
  ['.scope-yes', 'color:#4ADE80'],
  ['.scope-no', 'color:#F87171'],
  ['.meta-chip,.meta-chip b', 'color:#9CA3AF'],
  ['.card', 'background:#1F2937'],
  ['.vraag', 'background:#1E3A5F;border-left-color:#3B82F6'],
  ['.vraag .vraag-text', 'color:#DBEAFE'],
  ['.vraag .section-label', 'color:#93C5FD'],
  ['.afwijking', 'background:#3B2A0B;border-left-color:#F59E0B'],
  ['.afwijking li', 'color:#FDE68A'],
  ['.afwijking .section-label', 'color:#FCD34D'],
  ['.section-label', 'color:#9CA3AF'],
  ['.def-term,.vis-title,.prose h1,.prose h2,.prose h3,.prose strong', 'color:#F9FAFB'],
  ['.def-desc,.vis-note,.scope-col li,.prose,.bronnen li', 'color:#D1D5DB'],
  ['.vis-bron', 'color:#9CA3AF'],
  ['.vis-noot', 'color:#9CA3AF'],
  ['.vis-bron a', 'color:#60A5FA'],
  ['.scope-col li', 'border-bottom-color:#374151'],
  ['.def', 'border-bottom-color:#374151'],
  ['.vis-note', 'background:#111827;border-left-color:#1D4ED8'],
  ['.manifest,.footer', 'color:#9CA3AF;border-top-color:#374151'],
  ['.prose th,.prose td', 'border-color:#374151'],
  ['.prose th', 'color:#F9FAFB;background:#111827'],
  // Het groene label in de donkere kop: donkergroen vlak, lichtgroene tekst (ruim 4,5:1).
  ['.instelling-badge', 'background:#14532D;color:#BBF7D0'],
]

// Elke selector in een lijst krijgt het voorvoegsel: `.a,.b` wordt `html.dark .a,html.dark .b`.
const metVoorvoegsel = (voorvoegsel, selector) => selector.split(',').map(s => `${voorvoegsel} ${s}`).join(',')
const darkCss = voorvoegsel => DARK_RULES.map(([sel, decl]) => `${metVoorvoegsel(voorvoegsel, sel)}{${decl}}`).join('\n    ')

// Op een telefoon (#571, gemeten op 390 px): de figuurtitel viel rechts weg, de legendatitel naast de items
// maakte de legenda breder dan de figuur, en bij liggende staven lieten de namen op de y-as 64 px plotvlak
// over. Hieronder NARROW_PX: de titel afgebroken in regels en kleiner (de marge erboven groeit mee), de
// legendatitel boven de items, kleinere tick- en legendaletters, en de namen op de y-as van liggende staven
// afgebroken. De titel van een figuur van vóór #651 met noot hangt aan de bovenrand (CH-34); afgebroken stak zijn
// eerste regel 4 px boven de figuur uit (gemeten), vandaar 10 px padding erboven.
// Daarna (#579): jaartallen op een categorie-as kantelden 90° zodra ze niet naast elkaar pasten; dan staat om de
// zoveel jaar een label, het laatste jaar altijd (_nx, de breedte geschat op 6,5 px per teken van 11 px). Namen
// slaan niets over: elke naam hoort bij zijn staaf. Waardelabels krijgen de lettergrootte van de ticks (_nd). En na
// het tekenen groeit de figuur zo veel als het plotvlak tekortkomt (_ng): titel, ticks en een legenda van zes
// reeksen lieten 160 px over, en een rij liggende staven met een naam van twee regels liet 1 px tussen de namen.
// _fullLayout._size is de maat van het plotvlak; Plotly rekent zelf de rijen gelijk, dus elke rij krijgt de ruimte
// van de langste naam.
// Alleen kopieën, zoals DARK_FIGURE_JS (darkFigure.js); _o en _w van daar.
const NARROW_PX = 640
// Afbreken, de namen van liggende staven, de titel op de breedte van de grafiek en de waardelabels bij meer lijnen
// komen als tekst uit dezelfde functies als de chat (figuurAfbreken.js, figureLayout.js; #1503, #1504, #1516).
const NARROW_FIGURE_JS = `var _wr=${afbreken},_ln=${liggendeNamen},_rt=${rapportTitel},_lw=${meerLijnenZonderLabels};
function _tf(a){return _w(a,{tickfont:_w(a.tickfont,{size:11})})}
function _nl(l){l=_w(l);var t=l.title;if(_o(t)&&typeof t.text==='string'&&t.text.indexOf('<br>')<0){var s=_wr(t.text,42),n=s.split('<br>').length;l.title=_w(t,{text:s,font:_w(t.font,{size:14})});if(n>1){l.margin=_w(l.margin,{t:(l.margin&&l.margin.t||48)+17*(n-1)});if(t.yref==='container'&&t.yanchor==='top')l.title.pad=_w(t.pad,{t:10})}}
if(_o(l.legend)){var lt=l.legend.title;l.legend=_w(l.legend,{font:_w(l.legend.font,{size:11})});if(_o(lt)&&lt.text||typeof lt==='string')l.legend.title=_w(_o(lt)?lt:{text:lt},{side:'top'})}
Object.keys(l).forEach(function(k){if(/^[xy]axis\\d*$/.test(k)&&_o(l[k]))l[k]=_tf(l[k])});return l}
function _ny(l,d){var y=_o(l.yaxis)?l.yaxis:{},a=y.tickvals?null:_ln(d,_wr,24);if(!a||a.regels<2)return{layout:l,rij:0};
return{layout:_w(l,{yaxis:_w(y,{tickvals:a.tickvals,ticktext:a.ticktext})}),rij:a.tickvals.length*(a.regels*14+4)}}
function _tw(l,w){var t=_rt(l,w,_wr);return t.title===l.title?l:_w(l,{title:t.title,margin:_w(l.margin,{t:t.boven})})}
function _to(l){return function(w){var t=_rt(l,w,_wr),u={};if(t.title!==undefined){u.title=t.title;u['margin.t']=t.boven}return u}}
function _nx(l,d,w){var a=l.xaxis,c=[];if(!_o(a)||a.type!=='category'||a.tickvals||a.dtick||!Array.isArray(d))return l;
d.forEach(function(t){if(_o(t)&&t.orientation!=='h'&&Array.isArray(t.x))t.x.forEach(function(v){v=String(v);if(c.indexOf(v)<0)c.push(v)})});
if(c.length<3||!c.every(function(v){return /^\\d{4}/.test(v)}))return l;
var m=l.margin||{},p=Math.max(w-(m.l||60)-(m.r||24),1),n=Math.max.apply(null,c.map(function(v){return v.length})),k=Math.min(Math.ceil(c.length*(n*6.5+10)/p),c.length-1);
return k>1?_w(l,{xaxis:_w(a,{tickmode:'linear',tick0:(c.length-1)%k,dtick:k})}):l}
function _nd(d){return Array.isArray(d)?d.map(function(t){return _o(t)&&t.text!=null?_w(t,{textfont:_w(t.textfont,{size:11})}):t}):d}
function _ng(e,rij){var s=e._fullLayout&&e._fullLayout._size,tekort=s&&s.h>0?Math.max(220,rij)-s.h:0;if(tekort<1)return;var h=Math.round(e.getBoundingClientRect().height+tekort);e.style.height=h+'px';return Plotly.relayout(e,{height:h})}`

// Plotly zelf staat één keer in de head (plotlyBron.js, #486); hier alleen de grafiek. Een figuur die haar
// eigen hoogte meebrengt (liggende staven) houdt die; de andere krijgen de basishoogte uit de CSS (.plot-auto),
// op een telefoon hoger, zodat titel, ticklabels en legenda het plotvlak niet opeten (#571).
// Zonder titel (de kop erboven zegt het al, #579) is boven het plotvlak alleen ruimte nodig voor de bovenste tick.
// Op een telefoon geen sleepzoom (#740), zoals in de chat (figureLayout.js, #614): een veeg over de grafiek zoomde
// in waar de lezer wilde scrollen. Zonder dragmode roept Plotly bij een aanraking geen preventDefault aan.
const TOP_ZONDER_TITEL = 16

// `extraBoven`: de ruimte voor de bronregel boven het plotvlak (figuurNoot.js, metBronregel, #1257). Op een telefoon gaat
// het label van een trendbreuk uit de figuur (#1262): de noot eronder zegt het ook, en het label botste met de lijn.
// `naam`: het tekstalternatief van de grafiek, zoals in de chat (PlotlyFigure.jsx, figuurBeschrijving.js). Een wrapper met
// role="img" draagt de naam; wat Plotly tekent krijgt na elke tekenbeurt role="none" (_pr). Alleen role="img" volstond
// niet: een getagde PDF van Chromium maakte van de SVG-delen van Plotly elk een /Figure zonder /Alt. aria-hidden op de
// plot haalde ook de wrapper uit de PDF, en daarmee de naam.
// Op elke breedte (#1503, #1504): de titel breekt af op de breedte van de grafiek, en bij meer lijnen met waardelabels
// gaan die labels weg (ze lagen over elkaar; de waarden blijven in de hover). `__titelOp(w)` op de plot geeft de titel
// en bovenmarge voor een andere breedte: voor afdrukken (PRINT_JS) en de Word-afbeelding (rapportGrafieken.js).
// Modus "Systeem" (#1685): zonder klasse light/dark op <html> volgt de CSS een wissel van prefers-color-scheme, en de
// grafiek ook: bij `change` bouwt _t() data en layout opnieuw op uit de figuur zelf (een kopie, zodat de donkere
// omzetting nooit twee keer gebeurt) en tekent Plotly.react de grafiek over, met de smalle opmaak, de groei (_ng) en
// role="none" (_pr) erbij; de hoogte die de grafiek nu heeft (ook na de groei van _ng) blijft staan. De klasse wordt
// bij elke wissel opnieuw gelezen; met light of dark gebeurt er niets.
function plotlyHtml(figureJson, id, { titelWeg = false, extraBoven = 0, naam = '' } = {}) {
  const eigen = figureHeightOfJson(figureJson, 0)
  const div = eigen
    ? `<div id="${id}" class="plot" style="height:${eigen}px">`
    : `<div id="${id}" class="plot plot-auto">`
  const boven = (titelWeg ? TOP_ZONDER_TITEL : 48) + extraBoven
  return `<div class="card"><div class="plot-img" role="img" aria-label="${escapeHtml(naam)}">${div}</div></div></div>
    <script>(function(){${DARK_FIGURE_JS}
${NARROW_FIGURE_JS}
var f=${scriptSafe(figureJson)},_h=document.documentElement.classList,_mq=window.matchMedia&&window.matchMedia('(prefers-color-scheme:dark)'),_n=window.innerWidth<=${NARROW_PX},_e=document.getElementById('${id}'),_rij=0,_bw=_e.getBoundingClientRect().width||window.innerWidth-32,_cf={responsive:true,displayModeBar:false};
function _t(){var g=JSON.parse(JSON.stringify(f)),_d=_h.contains('dark')||(!_h.contains('light')&&!!_mq&&_mq.matches),_l=Object.assign({},g.layout,{paper_bgcolor:'transparent',plot_bgcolor:_d?'#111827':'#F9FAFB',margin:{t:${boven},r:24,b:48,l:60},font:{color:_d?'#D1D5DB':'#374151',family:'system-ui,sans-serif',size:12}}),_data=_lw(_d?_dd(g.data):g.data);if(_d)_l=_dl(_l);if(_n){var _y=_ny(_nl(_l),_data);_l=_nx(_y.layout,_data,_bw);_l.dragmode=false;_rij=_y.rij;_data=_nd(_data);if(Array.isArray(_l.annotations))_l.annotations=_l.annotations.filter(function(a){return !a||a.name!=='trendbreuk'})}_e.__titelOp=_to(_l);return{data:_data,layout:_tw(_l,_bw)}}
var _g=_t(),_p=Plotly.newPlot(_e,_g.data,_g.layout,_cf),_pr=function(){Array.prototype.forEach.call(_e.querySelectorAll('*'),function(n){n.setAttribute('role','none')})};if(_p&&typeof _p.then==='function')_p.then(function(){_pr();if(_e.on)_e.on('plotly_afterplot',_pr)});if(_n&&_p&&typeof _p.then==='function')_p.then(function(){return _ng(_e,_rij)});
function _wis(){if(_h.contains('light')||_h.contains('dark'))return;var g=_t();if(_e.layout&&_e.layout.height)g.layout.height=_e.layout.height;var p=Plotly.react(_e,g.data,g.layout,_cf);if(p&&typeof p.then==='function')p.then(function(){_pr();if(_n)return _ng(_e,_rij)})}
if(_mq&&_mq.addEventListener)_mq.addEventListener('change',_wis);else if(_mq&&_mq.addListener)_mq.addListener(_wis);})()</script>`
}

// Afdrukken als PDF (#622): de browser drukt af, het rapport zorgt dat het op A4 past. Licht thema (de
// printhandler zet de klasse), geen schaduwen of achtergrond, elke kaart en grafiek op één pagina, grafieken
// op de breedte van een A4-kolom (de handler hieronder tekent ze daarop over vóór het afdrukken).
// In Npuls-huisstijl (#1037, npulsHuisstijl.js): logo en de productnaam in de kop, zwarte tekst in de Npuls-letter.
// Oranje alleen op de titel (24 px, 18 pt: grote tekst, 3,06:1 op wit) en als lijn; blauw alleen op wit (4,78:1);
// op roze alleen zwart, want blauw op roze haalt 3,6:1. Roze vlakken met print-color-adjust, anders laat de
// browser ze weg. Het scherm verandert niet: daar staat het logoblok op display:none.
export const PRINT_BREEDTE = 680
// Bij Kort (#997) is een grafiek op papier lager, zodat twee figuren met de rest op twee A4'tjes passen
// (tests/e2e/rapport-kort-print.spec.js). PRINT_MAAT_CSS zet dezelfde grens al vóór het afdrukken, zodat
// voorbereiden() de grafiek op die hoogte overtekent.
const KORT_PLOT_HOOGTE = 170
const { oranje, zwart, roze, blauw } = NPULS
export const PRINT_CSS = `@media print{
    @page{size:A4;margin:14mm}
    @page kort{size:A4;margin:10mm 12mm}
    .vorm-kort{page:kort}
    html,body{background:#fff!important;min-height:0}
    body{font-size:12px;font-family:${NPULS_LETTER};font-weight:400;color:${zwart}}
    .header{padding:0 0 16px;border-bottom:2px solid ${oranje};break-after:avoid}
    .print-merk{display:flex;align-items:center;gap:8px;margin-bottom:12px;font-size:14px;font-weight:600;color:${zwart}}
    .print-merk svg{width:28px;height:28px;flex-shrink:0}
    .header-label{color:${blauw}}
    .header h1{font-size:24px;font-weight:600;color:${oranje}}
    .meta-chip,.instelling-badge,.vis-bron,.manifest{background:${roze};color:${zwart};-webkit-print-color-adjust:exact;print-color-adjust:exact}
    .meta-chip{padding:2px 8px;border-radius:4px}
    .vis-bron{margin-top:4px;padding:4px 8px;border-radius:4px}
    .manifest{padding:8px 12px;border-top:none;margin-top:16px}
    .meta-chip b,.vis-bron a{color:${zwart}}
    .section-label,.vraag .section-label,.afwijking .section-label{color:${zwart};font-weight:600;padding-bottom:3px;border-bottom:2px solid ${oranje}}
    .vis-title,.scope-title,.def-term,.prose h1,.prose h2,.prose h3{font-weight:600}
    .vraag .vraag-text,.def-term,.def-desc,.scope-col li,.vis-title,.vis-note,.prose,.prose h1,.prose h2,.prose h3,.bronnen li,.footer{color:${zwart}}
    .body{padding:16px 0 0;max-width:none}
    .card,.vraag,.header{box-shadow:none;break-inside:avoid;page-break-inside:avoid}
    .vis{break-inside:avoid;page-break-inside:avoid}
    .vis .card{margin:0;padding:0}
    .card{border:1px solid ${roze}}
    .plot,.plot-auto{max-height:330px}
    .scope-row{grid-template-columns:1fr 1fr}
    .manifest,.footer{break-inside:avoid}
    a,strong,.prose strong{color:${blauw}}
    .tabel-scroll{overflow:visible}
    .prose th,.prose td{border-color:${zwart}}
    .prose th{color:${zwart};font-weight:600;background:${NPULS.wit}}
    .prose thead{display:table-header-group}
    .prose tr{break-inside:avoid;page-break-inside:avoid}
    .vorm-kort .card{margin-bottom:10px;break-inside:auto;page-break-inside:auto}
    .vorm-kort .section-label{break-after:avoid;page-break-after:avoid}
    .vorm-kort .header{padding-bottom:8px}
    .vorm-kort .print-merk{margin-bottom:6px}
    .vorm-kort .body{padding-top:10px}
    .vorm-kort .vraag{padding:8px 12px;margin-bottom:10px}
    .vorm-kort .vraag .vraag-text{font-size:12px}
    .vorm-kort .conf{padding:10px 12px}
    .vorm-kort .vis{margin-bottom:8px}
    .vorm-kort .vis-title{font-size:11px;margin-bottom:2px}
    .vorm-kort .vis-bron,.vorm-kort .vis-noot{font-size:8px;margin-top:2px;padding:2px 6px}
    .vorm-kort .vis-note{margin-top:4px;padding:3px 8px;font-size:11px;line-height:1.4}
    .vorm-kort .manifest{font-size:8px;line-height:1.4;padding:4px 8px;margin-top:4px}
    .vorm-kort .footer{padding:2px 0 0;margin-top:0;border-top:0;font-size:8px}
    .vorm-kort .plot,.vorm-kort .plot-auto{max-height:${KORT_PLOT_HOOGTE}px}
    .compact{padding:6px 10px;margin-bottom:6px}
    .compact .section-label{margin-bottom:4px}
    .compact .scope-row{gap:12px}
    .compact .scope-col li{padding:1px 0 1px 14px;border:0}
    .compact .scope-col li::before{top:6px;width:5px;height:5px}
    .compact .scope-title{font-size:9px;margin-bottom:1px}
    .compact .scope-col li,.compact .def-term,.compact .def-desc,.compact .bronnen li{font-size:8px;line-height:1.25}
    .compact .def{display:block;padding:1px 0;border:0}
    .compact .def-term{display:inline;margin-right:4px}
    .compact .def-desc,.compact .def-lijst,.compact .def-lijst li{display:inline;margin:0;padding:0}
    .compact .def-lijst li+li::before{content:' '}
    .compact .bronnen li{margin:0}
  }`
// De grafiek past in haar kader (#1505): voorbereiden() geeft Plotly de breedte van .plot-img, niet die van de body. Dat
// meet het nog op het scherm; daarom gelden de maten van de printopmaak (rand en padding van de kaarten) ook zolang het
// rapport voor afdrukken klaarstaat (data-print-thema). Zo is .plot-img bij het meten even breed als op papier. Ook de
// titel breekt opnieuw af, op die breedte (#1503); herstellen() breekt hem weer af voor het scherm.
export const PRINT_MAAT_CSS = `html[data-print-thema] .body{padding:16px 0 0;max-width:none}
  html[data-print-thema] .vis .card{margin:0;padding:0}
  html[data-print-thema] .card{padding:24px;border:1px solid ${roze}}
  html[data-print-thema] .vorm-kort .plot,html[data-print-thema] .vorm-kort .plot-auto{max-height:${KORT_PLOT_HOOGTE}px}
  html[data-print-thema] .vorm-kort .card{padding:10px 12px}
  html[data-print-thema] .vorm-kort .vis .card{padding:0}`
// Het bericht van de app ('edudata:print', WorkbookPrint.jsx): het rapport staat in een sandbox-frame met een
// opaque origin, dus de app kan print() niet zelf aanroepen. Alleen een bericht van de app zelf telt (#634). Vóór het afdrukken: licht thema en grafieken op
// A4-breedte; erna alles terug. Een rapport van vóór deze build kent het bericht niet: de app toont dan geen knop.
export const PRINT_BERICHT = 'edudata:print'
export const PRINT_JS = `(function(){
  var H=document.documentElement,B=document.body;
  function plots(){return Array.prototype.slice.call(document.querySelectorAll('.js-plotly-plot'))}
  function kader(e){var p=e.closest&&e.closest('.plot-img');return p&&p.clientWidth||0}
  function metTitel(e,u,w){return e.__titelOp&&w>0?Object.assign(u,e.__titelOp(w)):u}
  function voorbereiden(){
    H.setAttribute('data-print-thema',H.classList.contains('dark')?'dark':H.classList.contains('light')?'light':'');
    H.classList.remove('dark');H.classList.add('light');
    B.style.width='${PRINT_BREEDTE}px';
    if(window.Plotly)plots().forEach(function(e){var w=Math.min(kader(e)||${PRINT_BREEDTE},${PRINT_BREEDTE});Plotly.relayout(e,metTitel(e,{width:w,height:Math.min(e.getBoundingClientRect().height||330,330)},w))});
  }
  function herstellen(){
    var t=H.getAttribute('data-print-thema');H.classList.remove('light');if(t)H.classList.add(t);H.removeAttribute('data-print-thema');
    B.style.width='';
    if(window.Plotly)plots().forEach(function(e){Plotly.relayout(e,metTitel(e,{width:null,height:null,autosize:true},kader(e)))});
  }
  window.__edudataPrint={voorbereiden:voorbereiden,herstellen:herstellen};
  window.addEventListener('afterprint',herstellen);
  window.addEventListener('message',function(ev){if(ev.source!==window.parent||ev.data!=='${PRINT_BERICHT}')return;voorbereiden();setTimeout(function(){window.print()},150)});
})()`

// Waar het rapport meetbaar afwijkt van de vraag, uit code (#734): vóór alles, ook vóór de onderzoeksvraag.
function afwijkingHtml(afwijkingen) {
  const regels = (Array.isArray(afwijkingen) ? afwijkingen : []).filter(r => typeof r === 'string' && r.trim())
  if (!regels.length) return ''
  return `<div class="afwijking" role="note"><h2 class="section-label">Afwijking van je vraag</h2><ul>${bullets(regels)}</ul></div>`
}

// AI Act art. 50 (docs/compliance/ai-act-art-50.md): de tekst van het rapport schrijft een AI-model. Machine-leesbaar
// in de kop van het document (`ai-generated`: de schrijfwijze van een meta-naam; de chat-API heet het `ai_generated`);
// zichtbaar in de auteursregel hieronder.
export const AI_META = `<meta name="generator" content="${PRODUCTNAAM} (AI-assistent)"><meta name="ai-generated" content="true">`

// Wie het rapport opstelde, en waarmee (#748): de gebruiker blijft eigenaar, het gebruik van de tool staat erbij. De
// naam is PRODUCTNAAM (#1122), dezelfde als in de kop en de voet; de Word- en Markdown-export lezen deze regel uit het
// rapport, dus ook daar.
export function auteursregel(auteur) {
  const naam = String(auteur || '').trim()
  return naam
    ? `Opgesteld door <b>${escapeHtml(naam)}</b> met ${PRODUCTNAAM} (AI-assistent)`
    : `Opgesteld met ${PRODUCTNAAM} (AI-assistent)`
}

// Een definitie van meer zinnen leest sneller als opsomming (#748); een zin begint met een hoofdletter of cijfer.
export function definitieDelen(tekst) {
  const schoon = String(tekst || '').replace(/\s+/g, ' ').trim()
  return schoon.split(/(?<=[.!?])\s+(?=[A-Z0-9])/).map(d => d.trim()).filter(Boolean)
}

function definitieHtml(tekst) {
  const delen = definitieDelen(tekst)
  if (delen.length < 2) return escapeHtml(delen[0] || '')
  return `<ul class="def-lijst">${delen.map(d => `<li>${escapeHtml(d)}</li>`).join('')}</ul>`
}

// Een sectie in een kaart. `compact`: bij Kort staan reikwijdte, definities en bronnen kleiner achteraan (#997).
const kaart = (inhoud, compact, klasse = '') => `<div class="card${klasse}${compact ? ' compact' : ''}">${inhoud}</div>`

export function buildReportHtml(spec, { instelling = '' } = {}) {
  const s = spec || {}
  // De vorm die de gebruiker koos (#997): de volgorde van de secties (rapportvorm.js). Een ouder rapport is Uitgebreid.
  const vorm = vormVan(s.vorm)
  const compact = vorm === KORT
  const datum = s.datum || new Date().toLocaleDateString('nl-NL', { day: 'numeric', month: 'long', year: 'numeric' })
  const definitionHtml = (s.definities || []).map(d =>
    `<div class="def">
       <span class="def-term">${escapeHtml(d.begrip || '')}</span>
       <div class="def-desc">${definitieHtml(d.definitie || d || '')}</div>
     </div>`
  ).join('')

  const beantwoordt = (s.beantwoordt || []).length
    ? `<div class="scope-col">
        <h3 class="scope-title scope-yes">Wat dit rapport wel beantwoordt</h3>
        <ul>${bullets(s.beantwoordt)}</ul>
      </div>`
    : ''

  const beantwoordtNiet = (s.beantwoordt_niet || []).length
    ? `<div class="scope-col">
        <h3 class="scope-title scope-no">Wat dit rapport niet beantwoordt</h3>
        <ul>${bullets(s.beantwoordt_niet)}</ul>
      </div>`
    : ''

  const scopeHtml = (beantwoordt || beantwoordtNiet)
    ? kaart(`
        <h2 class="section-label">Reikwijdte</h2>
        <div class="scope-row">${beantwoordt}${beantwoordtNiet}</div>
      `, compact)
    : ''

  const visualisaties = (s.visualisaties || []).map((v, i) => {
    const kop = v.titel || `Visualisatie ${i + 1}`
    // De afrondingsnoot als tekstregel onder de grafiek, vóór de bronregel (#651); daarna de noten van de figuur zelf:
    // trendbreuk, grafiekregel, ondergrens (#1261, #1262, #1264).
    const { figureJson, noot } = scheidNootJson(v.figure_json)
    const figuur = zonderDubbeleTitel(figureJson, kop)
    // De bron ín de figuur, voor afdruk en Word (#1257): de PNG voor Word komt uit deze figuur (rapportGrafieken.js).
    const metBron = metBronregelJson(figuur.figureJson)
    const noten = [noot, ...figuurNotenJson(figureJson)].filter(Boolean)
    // Een figuur zonder data (of onleesbaar) heeft geen beschrijving; dan noemt de kop haar.
    const naam = figuurBeschrijving(leesFiguur(figureJson)) || `Grafiek: ${kop}`
    return `<div class="vis">
       <h3 class="vis-title">${escapeHtml(kop)}</h3>
       ${plotlyHtml(metBron.figureJson, `rp${i}`, { titelWeg: figuur.titelWeg, extraBoven: metBron.extraBoven, naam })}
       ${noten.map(n => `<p class="vis-noot">${escapeHtml(n)}</p>`).join('')}
       ${bronregelHtml(v.bron)}
       ${v.toelichting ? `<p class="vis-note">${escapeHtml(v.toelichting)}</p>` : ''}
     </div>`
  }).join('')

  const conclusieProse = mdToHtml(escapeHtml(s.conclusie || ''))
  const conclusieHtml = conclusieProse
    ? kaart(`
        <h2 class="section-label">Conclusie</h2>
        <div class="prose">${conclusieProse}</div>
      `, false, ' conf')
    : ''

  const verantwoording = manifestHtml(s.manifest)

  const bronnen = (s.bronnen || [])
  const bronnenHtml = bronnen.length
    ? kaart(`
        <h2 class="section-label">Bronnen</h2>
        <ol class="bronnen">${bronnen.map(b => `<li>${escapeHtml(b)}</li>`).join('')}</ol>
      `, compact)
    : ''

  const tabellen = (Array.isArray(s.tabellen) ? s.tabellen : []).map(chattabelHtml).join('')

  // Elke sectie na de onderzoeksvraag; de volgorde komt uit de vorm (rapportvorm.js), een lege sectie valt weg.
  const secties = {
    reikwijdte: scopeHtml,
    definities: definitionHtml ? kaart(`<h2 class="section-label">Gekozen definities</h2>${definitionHtml}`, compact) : '',
    visualisaties: visualisaties ? kaart(`<h2 class="section-label">Visualisaties</h2>${visualisaties}`, false) : '',
    tabellen: tabellen ? kaart(`<h2 class="section-label">Tabellen</h2>${tabellen}`, false) : '',
    conclusie: conclusieHtml,
    bronnen: bronnenHtml,
  }

  const instellingBadge = instelling
    ? `<div class="instelling-badge">${escapeHtml(instelling)}</div>`
    : ''

  return `<!DOCTYPE html><html lang="nl"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
${AI_META}
<title>${escapeHtml(s.title || 'Rapport')}</title>
${(s.visualisaties || []).length ? plotlyScript() : ''}
<style>
  *{box-sizing:border-box;margin:0;padding:0}
  body{font-family:system-ui,-apple-system,sans-serif;font-size:14px;color:#111827;background:#F3F4F6;min-height:100vh}
  .header{background:#fff;border-bottom:1px solid #E5E7EB;padding:28px 32px}
  .header-top{display:flex;align-items:flex-start;justify-content:space-between;gap:16px}
  .print-merk{display:none}
  .header-label{font-size:.7rem;font-weight:700;color:#2563EB;text-transform:uppercase;letter-spacing:.06em;margin-bottom:6px}
  .header h1{font-size:1.35rem;font-weight:800;color:#111827;line-height:1.3;hyphens:auto;-webkit-hyphens:auto}
  .meta{margin-top:8px;display:flex;flex-wrap:wrap;gap:14px;align-items:center}
  .meta-chip{font-size:.74rem;color:#6B7280}
  .meta-chip b{color:#374151;font-weight:600}
  .instelling-badge{display:flex;align-items:center;gap:6px;background:#DCFCE7;color:#15803D;font-size:.75rem;font-weight:700;padding:5px 10px;border-radius:6px;width:fit-content;flex-shrink:0}
  .body{padding:28px 32px;max-width:1100px;margin:0 auto}
  .card{background:#fff;border-radius:10px;padding:24px;box-shadow:0 1px 3px rgba(0,0,0,.07);margin-bottom:20px}
  .section-label{font-size:.7rem;font-weight:700;color:#6B7280;text-transform:uppercase;letter-spacing:.06em;margin-bottom:12px}
  .afwijking{border-left:4px solid #D97706;background:#FFFBEB;border-radius:0 10px 10px 0;padding:16px 24px;margin-bottom:20px}
  .afwijking ul{margin:0;padding-left:1.1em}
  .afwijking li{color:#78350F;font-weight:600;line-height:1.5}
  .vraag{border-left:4px solid #2563EB;background:#EFF6FF;border-radius:0 10px 10px 0;padding:20px 24px;margin-bottom:20px}
  .vraag .section-label{color:#1D4ED8;margin-bottom:6px}
  .vraag .vraag-text{font-size:1.05rem;font-weight:700;color:#1E3A8A;line-height:1.5}
  .scope-row{display:grid;grid-template-columns:1fr 1fr;gap:24px}
  .scope-col ul{list-style:none}
  .scope-col li{position:relative;padding:8px 0 8px 24px;border-bottom:1px solid #F3F4F6;font-size:.9rem;color:#4B5563}
  .scope-col li:last-child{border-bottom:none}
  .scope-col li::before{content:'';position:absolute;left:4px;top:14px;width:7px;height:7px;border-radius:50%}
  .scope-title{font-size:.8rem;font-weight:700;margin-bottom:4px}
  .scope-yes{color:#15803D}.scope-yes::before{content:'✓ '}
  .scope-no{color:#B91C1C}.scope-no::before{content:'✗ '}
  .scope-col.yes li::before{background:#22C55E}.scope-col.no li::before{background:#EF4444}
  .def{display:flex;gap:12px;padding:10px 0;border-bottom:1px solid #F3F4F6}
  .def:last-child{border-bottom:none}
  .def-term{flex:0 0 34%;font-weight:700;color:#111827;font-size:.92rem}
  .def-desc{flex:1;color:#4B5563;font-size:.9rem;line-height:1.5}
  .def-lijst{margin:0;padding-left:1.1em}
  .def-lijst li{margin:0 0 .25em}
  .vis-title{font-size:1.05rem;font-weight:700;color:#111827;margin-bottom:12px}
  .tab+.tab{margin-top:20px}
  .plot-auto{height:360px}
  .vis-noot{margin-top:8px;color:#6B7280;font-size:.8rem;line-height:1.45}
  .vis-bron{margin-top:8px;color:#6B7280;font-size:.8rem;line-height:1.5}
  .vis-bron a{color:#2563EB;text-decoration:underline}
  .vis-note{margin-top:14px;color:#4B5563;line-height:1.6;font-size:.92rem;background:#F9FAFB;border-left:3px solid #DBEAFE;padding:12px 16px;border-radius:0 6px 6px 0}
  .conf{background:#fff}
  .prose{line-height:1.7;color:#374151}
  .prose h1,.prose h2,.prose h3{font-weight:700;margin:1em 0 .4em;color:#111827}
  .prose ul,.prose ol{margin:.5em 0;padding-left:1.4em}
  .prose li{margin:.3em 0}
  .tabel-scroll{overflow-x:auto;margin:.75em 0}
  .prose table{border-collapse:collapse;width:100%;font-size:.88rem;line-height:1.45}
  .prose th,.prose td{border:1px solid #E5E7EB;padding:6px 10px;text-align:left;vertical-align:top;overflow-wrap:normal}
  .prose th{font-weight:700;color:#111827;background:#F9FAFB}
  .prose strong{color:#111827}
  .prose p{margin:.5em 0}
  .bronnen{margin-left:20px}
  .bronnen li{color:#4B5563;font-size:.88rem;line-height:1.6;margin:.3em 0}
  .manifest{color:#4B5563;font-size:.7rem;line-height:1.6;padding:12px 32px 0;border-top:1px solid #F3F4F6;margin-top:8px}
  .footer{text-align:center;color:#4B5563;font-size:.72rem;padding:20px 32px 32px;border-top:1px solid #F3F4F6;margin-top:8px}
  .header h1,.vraag-text,.scope-col li,.def-desc,.vis-note,.vis-noot,.vis-bron,.prose,.bronnen li,.manifest{overflow-wrap:anywhere}
  .compact{padding:16px 24px}
  .compact .section-label{margin-bottom:6px}
  .compact .scope-col li{padding:3px 0 3px 18px;font-size:.8rem}
  .compact .scope-col li::before{top:9px}
  .compact .def{padding:3px 0}
  .compact .def-term,.compact .def-desc,.compact .bronnen li{font-size:.8rem;line-height:1.45}
  @media(max-width:640px){.scope-row{grid-template-columns:1fr}.body{padding:16px}.header{padding:20px 16px}.header-top{flex-direction:column}.def{flex-direction:column;gap:4px}.card{padding:16px}.vis .card{padding:0;margin:0 -16px}.plot-auto{height:420px}.header-label,.section-label,.manifest,.footer{font-size:.75rem}}
  ${PRINT_CSS}
  ${PRINT_MAAT_CSS}
  ${darkCss('html.dark')}
  @media(prefers-color-scheme:dark){
    ${darkCss('html:not(.light)')}
  }
</style>
</head><body data-vorm="${vorm}" class="vorm-${vorm}">
<div class="header">
  <div class="print-merk">${NPULS_LOGO_SVG}<span>${NPULS_PRODUCTNAAM}</span></div>
  <div class="header-top">
    <div>
      <div class="header-label">Rapport</div>
      <h1>${escapeHtml(s.title || 'Rapport')}</h1>
      <div class="meta">
        <span class="meta-chip">Gegenereerd op <b>${escapeHtml(datum)}</b></span>
        <span class="meta-chip">${auteursregel(s.auteur)}</span>
      </div>
    </div>
    ${instellingBadge}
  </div>
</div>
<div class="body">
  ${afwijkingHtml(s.afwijkingen)}
  <div class="vraag">
    <h2 class="section-label">Onderzoeksvraag</h2>
    <div class="vraag-text">${escapeHtml(s.onderzoeksvraag || '')}</div>
  </div>
  ${VOLGORDE[vorm].map(k => secties[k]).filter(Boolean).join('\n  ')}
</div>
${verantwoording}
<div class="footer">Gegenereerd door ${PRODUCTNAAM} · Gebaseerd op open onderwijsdata</div>
<script>${PRINT_JS}</script>
</body></html>`
}

// Herkomst van het rapport (#345), compact onder de bronnen: model, prompt-, catalogus-,
// app- en dataversie, en of seed/temperature het model echt bereikten, en de rapportvorm (#997).
export function manifestHtml(manifest) {
  const regels = manifestRegels(manifest)
  if (!regels) return ''
  return `<div class="manifest">
    <div>Verantwoording: ${escapeHtml(regels.verantwoording)}</div>
    ${regels.dataversie ? `<div>Dataversie: ${escapeHtml(regels.dataversie)}</div>` : ''}
  </div>`
}