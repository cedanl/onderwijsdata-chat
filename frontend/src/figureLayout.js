import { titelOpBreedte } from './figureTitel'
import { KAART_HOOGTE, kaartPassend, kaartStijl } from './kaartBeeld'

// A chart that brings its own height gets it: horizontal bars grow with the number of
// categories, and the fixed height of the chat or the report squashed 18 of them together.
export function figureHeight(layout, base) {
  const height = layout?.height
  return typeof height === 'number' && height > 0 ? height : base
}

export function figureHeightOfJson(figureJson, base) {
  try {
    return figureHeight(JSON.parse(figureJson)?.layout, base)
  } catch {
    return base
  }
}

// The server puts the legend under the chart. A stored chart from before that, or one without a
// place of its own, gets the same: to the right it took a third of the width, on a phone nearly all.
const LEGEND_BELOW = { orientation: 'h', x: 0, xanchor: 'left', yref: 'container', y: 0, yanchor: 'bottom' }

export function legendBelow(legend) {
  const placed = legend && (legend.x != null || legend.y != null || legend.orientation != null)
  return placed ? legend : { ...LEGEND_BELOW, ...legend }
}

// A stored chart from before the server drew a highlighted bar as one series has a series per
// bar, named after its own bar: its legend only repeats the axis.
export function legendRepeatsAxis(data) {
  return Array.isArray(data) && data.length > 1 &&
    data.every(t => Array.isArray(t.x) && t.x.length === 1 && String(t.name) === String(t.x[0]))
}

const CHART_MARGIN = { l: 48, r: 24, b: 40 }
const MAP_MARGIN = { l: 0, r: 0, b: 0 }
const BASE_TOP_MARGIN = 32
// The title starts at 5% of the width (Plotly's template), above a map that runs to the edge too, so
// it gets the width of a chart's plot area: the room to its right absorbs wider letters (#587).
const TITLE_SIDES = CHART_MARGIN.l + CHART_MARGIN.r

const LIGHT = { bg: '#fff', font: '#374151', legendBg: 'rgba(255,255,255,0.8)', legendBorder: '#ddd' }
const DARK = { bg: '#1E293B', font: '#E2E8F0', legendBg: 'rgba(30,41,59,0.9)', legendBorder: '#475569' }

export function isMapFigure(figure) {
  return Boolean(figure.data?.some(t => t.type?.includes('choropleth')))
}

// The server bakes a dark title colour (#222) into the figure, and that beats the chat's font colour:
// in the dark theme it gets the light colour of darkFigure.js.
function darkTitle(title) {
  if (!title || typeof title !== 'object') return title
  return { ...title, font: { ...title.font, color: '#F9FAFB' } }
}

// The layout of a chart in the chat, for the theme and the width the chart really has (0 while that
// is unknown). A long title is broken into lines, with their height added to the top margin; the
// figure itself stays as it is, so the CSV export reads the unbroken title.
// Tot deze breedte (px) is het scherm er een om aan te raken: geen sleepzoom, de tik toont de waarde (#614).
export const TOUCH_WIDTH = 600
export const HOVER_DISTANCE = 40
// Tot deze breedte (px) past het label van een trendbreuk niet naast zijn lijn (#1262): het gaat uit de figuur, de
// noot onder de grafiek noemt de breuk met haar bron.
export const BREUKLABEL_WIDTH = 480
const TRENDBREUK = 'trendbreuk'

function zonderBreuklabels(annotations, width) {
  if (!Array.isArray(annotations) || !(width > 0 && width <= BREUKLABEL_WIDTH)) return undefined
  return annotations.filter(a => a?.name !== TRENDBREUK)
}

// Tot deze breedte (px) staan de waardelabels van een lijn te dicht op elkaar (#1382): ze overlapten op een telefoon.
// Eén lijn houdt dan alleen het label van het eerste en het laatste punt (het begin en het eind van de trend); bij meer lijnen gaan de labels weg (die van
// verschillende lijnen bij dezelfde x botsten). De waarden blijven in de tik/hover en in "Toon de waarden".
export const LABEL_WIDTH = 480

const isLijnMetLabels = t => (t?.type ?? 'scatter') === 'scatter' && typeof t.mode === 'string' &&
  t.mode.split('+').includes('text') && t.mode.split('+').includes('lines')

const zonderText = mode => mode.split('+').filter(m => m !== 'text').join('+')

// De traces van een grafiek in de chat, voor de breedte die ze echt heeft. Boven LABEL_WIDTH (of bij een nog
// onbekende breedte) is dat figure.data zelf; eronder nieuwe traces, zodat de figuur (CSV, rapport) blijft zoals ze is.
export function chatFigureData(figure, width) {
  const data = figure?.data
  if (!Array.isArray(data) || !(width > 0 && width <= LABEL_WIDTH)) return data
  const lijnen = data.filter(isLijnMetLabels)
  if (!lijnen.length) return data
  return data.map(t => {
    if (!isLijnMetLabels(t)) return t
    if (lijnen.length > 1 || !Array.isArray(t.text)) return { ...t, mode: zonderText(t.mode) }
    // Via texttemplate, niet via text: de tik/hover leest text, en die blijft per punt zoals hij was.
    const laatste = t.text.length - 1
    const sjabloon = i => (Array.isArray(t.texttemplate) ? t.texttemplate[i] : t.texttemplate) ?? '%{text}'
    return { ...t, texttemplate: t.text.map((_, i) => (i === 0 || i === laatste ? sjabloon(i) : '')) }
  })
}

export function chatFigureLayout(figure, dark, width) {
  const isMap = isMapFigure(figure)
  const colours = dark ? DARK : LIGHT
  const top = BASE_TOP_MARGIN
  const { title, extra } = titelOpBreedte(figure.layout?.title, width - TITLE_SIDES, top)
  // Een kaart past op de breedte die ze heeft, met de achtergrond van het thema (#642).
  const kaart = isMap && figure.layout?.map && {
    map: {
      ...figure.layout.map,
      ...kaartPassend(figure.data, width, KAART_HOOGTE - top - extra, figure.layout?.coloraxis?.showscale !== false),
      style: kaartStijl(colours.bg),
    },
  }
  return {
    ...figure.layout,
    ...kaart,
    ...(title !== undefined && { title: dark ? darkTitle(title) : title }),
    paper_bgcolor: colours.bg,
    plot_bgcolor: colours.bg,
    margin: { ...(isMap ? MAP_MARGIN : CHART_MARGIN), t: top + extra },
    // Op een telefoon 12,5 px, de ondergrens voor leesbare lagen (#613); breder blijft 12.
    font: { family: 'system-ui, sans-serif', size: width > 0 && width <= TOUCH_WIDTH ? 12.5 : 12, color: colours.font },
    legend: {
      ...legendBelow(figure.layout?.legend),
      bgcolor: colours.legendBg,
      bordercolor: colours.legendBorder,
      font: { color: colours.font },
    },
    ...(legendRepeatsAxis(figure.data) && { showlegend: false }),
    ...(zonderBreuklabels(figure.layout?.annotations, width) && { annotations: zonderBreuklabels(figure.layout.annotations, width) }),
    // Op een telefoon is een tik de enige weg naar een waarde (#614): geen zoom-sleep die de tik opeet, het
    // dichtstbijzijnde punt binnen 40 px (tikdoel), en een tooltip in de kleuren van het thema.
    hovermode: 'closest',
    hoverdistance: HOVER_DISTANCE,
    ...(width > 0 && width <= TOUCH_WIDTH && { dragmode: false }),
    hoverlabel: { bgcolor: colours.legendBg, bordercolor: colours.legendBorder, font: { color: colours.font, size: 13 } },
    autosize: true,
  }
}
