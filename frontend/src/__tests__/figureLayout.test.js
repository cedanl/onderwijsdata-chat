import { describe, it, expect } from 'vitest'
import { LABEL_WIDTH, NAMEN_PLOTVLAK, TOUCH_WIDTH, chatFigureData, chatFigureLayout, figureHeight, figureHeightOfJson, legendBelow, legendRepeatsAxis } from '../figureLayout'
import STAVEN from './fixtures/liggendeStavenTelefoon.json'
import { figuurTabel } from '../figuurTabel'
import { figureCsvFilename } from '../figureCsv'
import { DARK_ASSEN, DARK_FIGURE_JS } from '../darkFigure'

// Horizontal bars grow with the number of categories; a fixed 340 px squashed 18 of them.
describe('figureHeight', () => {
  it('uses the height the server gave the chart', () => {
    expect(figureHeight({ height: 526 }, 340)).toBe(526)
  })

  it('falls back on the base height without one', () => {
    expect(figureHeight({}, 340)).toBe(340)
    expect(figureHeight(undefined, 360)).toBe(360)
    expect(figureHeight({ height: 0 }, 340)).toBe(340)
    expect(figureHeight({ height: '600' }, 340)).toBe(340)
  })

  it('reads the figure JSON of a report, and falls back on invalid JSON', () => {
    expect(figureHeightOfJson(JSON.stringify({ data: [], layout: { height: 700 } }), 360)).toBe(700)
    expect(figureHeightOfJson('{niet json', 360)).toBe(360)
  })
})

describe('legendBelow', () => {
  it('puts a legend without a place of its own under the chart, keeping its title and colours', () => {
    const legend = legendBelow({ title: { text: 'Instelling' }, bgcolor: '#fff' })
    expect(legend).toMatchObject({ orientation: 'h', yref: 'container', y: 0, yanchor: 'bottom' })
    expect(legend.title.text).toBe('Instelling')
    expect(legendBelow(undefined)).toMatchObject({ orientation: 'h', y: 0 })
  })

  it('leaves a legend that has a place where it is', () => {
    const placed = { x: 0.02, y: 0.98 }
    expect(legendBelow(placed)).toBe(placed)
    expect(legendBelow({ orientation: 'v' })).toEqual({ orientation: 'v' })
  })
})

describe('legendRepeatsAxis', () => {
  const bar = (name, x = name) => ({ type: 'bar', name, x: [x], y: [1] })

  it('recognises a series per bar, named after its own bar', () => {
    expect(legendRepeatsAxis([bar('UvA'), bar('VU')])).toBe(true)
  })

  it('keeps the legend of real groups', () => {
    expect(legendRepeatsAxis([bar('Man', 'UvA'), bar('Vrouw', 'UvA')])).toBe(false)
    expect(legendRepeatsAxis([{ name: 'hbo', x: ['2023', '2024'], y: [1, 2] }, { name: 'wo', x: ['2023', '2024'], y: [3, 4] }])).toBe(false)
    expect(legendRepeatsAxis([bar('UvA')])).toBe(false)
    expect(legendRepeatsAxis(undefined)).toBe(false)
  })
})

// #587: the chat showed a long title on one line, and on a phone its end fell off the figure.
describe('chatFigureLayout', () => {
  const ISSUE = 'Mbo-studenten totaal (incl. extranei), 2020/2021 – 2024/2025'
  const LINE = 16 * 1.3
  const title = { text: ISSUE, font: { size: 16, color: '#222' } }
  // The place create_plot gave a title with a note before #651; stored charts still have it.
  const atTop = { ...title, yref: 'container', yanchor: 'top', y: 0.98 }
  const bar = layout => ({ data: [{ type: 'bar', x: ['2020/2021'], y: [1] }], layout })
  const map = layout => ({ data: [{ type: 'choroplethmap', locations: ['PV20'], z: [1] }], layout })
  const lines = layout => layout.title.text.split('<br>').length

  it('leaves title and top margin alone while the width is unknown', () => {
    const layout = chatFigureLayout(bar({ title, margin: { t: 60 } }), false, 0)
    expect(layout.title).toEqual(title)
    expect(layout.margin).toEqual({ l: 48, r: 24, t: 32, b: 40 })
  })

  it('breaks a long title on a phone and raises the top margin by the extra lines', () => {
    const layout = chatFigureLayout(bar({ title }), false, 336)
    expect(lines(layout)).toBeGreaterThan(1)
    expect(layout.title.text.replaceAll('<br>', ' ')).toBe(ISSUE)
    expect(layout.margin.t).toBeCloseTo(32 + (lines(layout) - 1) * LINE)
    expect(layout.title.font).toEqual(title.font)
  })

  it('keeps a title that fits on one line, and exactly the old top margin', () => {
    const layout = chatFigureLayout(bar({ title }), false, 1280)
    expect(layout.title.text).toBe(ISSUE)
    expect(layout.margin.t).toBe(32)
  })

  // #651: the note is a line under the chart, so the 100 px a stored chart brings for it is not needed.
  it('ignores the top margin the server gave a stored chart with a note', () => {
    expect(chatFigureLayout(bar({ title: atTop, margin: { t: 100 } }), false, 1280).margin.t).toBe(32)
  })

  it('keeps the place of a title at the top and adds only the extra lines to the chat margin', () => {
    const layout = chatFigureLayout(bar({ title: atTop, margin: { t: 100 } }), false, 336)
    expect(layout.margin.t).toBeCloseTo(32 + (lines(layout) - 1) * LINE)
    expect(layout.title).toMatchObject({ yref: 'container', yanchor: 'top', y: 0.98 })
  })

  it('gives a map the same title treatment', () => {
    const layout = chatFigureLayout(map({ title }), false, 336)
    expect(lines(layout)).toBeGreaterThan(1)
    expect(layout.margin).toEqual({ l: 0, r: 0, t: 32 + (lines(layout) - 1) * LINE, b: 0 })
  })

  it('accepts a title given as a string', () => {
    const layout = chatFigureLayout(bar({ title: ISSUE }), false, 336)
    expect(lines(layout)).toBeGreaterThan(1)
    expect(chatFigureLayout(bar({ title: 'Kort' }), false, 336).title).toBe('Kort')
  })

  it('leaves the figure alone, so the CSV file name keeps the unbroken title', () => {
    const figure = bar({ title: atTop, margin: { t: 100 } })
    const before = structuredClone(figure)
    chatFigureLayout(figure, true, 336)
    expect(figure).toEqual(before)
    expect(figureCsvFilename(figure)).not.toContain('br')
  })

  it('gives the title a light colour in the dark theme, and keeps it in the light one', () => {
    const dark = chatFigureLayout(bar({ title: atTop, margin: { t: 100 } }), true, 336)
    expect(dark.title.font).toEqual({ size: 16, color: '#F9FAFB' })
    expect(dark.paper_bgcolor).toBe('#1E293B')
    const light = chatFigureLayout(bar({ title: atTop, margin: { t: 100 } }), false, 336)
    expect(light.title.font.color).toBe('#222')
  })

  it('adds no title to a figure without one', () => {
    expect(chatFigureLayout(bar({}), true, 336)).not.toHaveProperty('title')
    expect(chatFigureLayout({ data: [] }, false, 336).margin.t).toBe(32)
  })
})

// #642: een kaart viel op 390 px links en rechts weg, en had een witte achtergrond in het donkere thema.
describe('chatFigureLayout op een kaart', () => {
  const kaart = {
    data: [{ type: 'choroplethmap', geojson: { features: [{ geometry: { type: 'Polygon', coordinates: [[[3.36, 50.75], [7.23, 50.75], [7.23, 53.55], [3.36, 50.75]]] } }] } }],
    layout: { map: { center: { lat: 52.3, lon: 5.3 }, zoom: 6, style: 'white-bg' }, coloraxis: {} },
  }

  it('zoomt uit op een telefoon en houdt het centrum op de gebieden', () => {
    const { map } = chatFigureLayout(kaart, false, 390)
    expect(map.zoom).toBeLessThan(6)
    expect(map.center.lon).toBeCloseTo(5.295, 2)
    expect(chatFigureLayout(kaart, false, 1280).map.zoom).toBeGreaterThan(map.zoom)
  })

  it('geeft de kaart de achtergrond van het thema', () => {
    const achtergrond = l => l.map.style.layers[0].paint['background-color']
    expect(achtergrond(chatFigureLayout(kaart, true, 390))).toBe('#1E293B')
    expect(achtergrond(chatFigureLayout(kaart, false, 390))).toBe('#fff')
  })

  it('laat zoom en centrum van de server staan zolang de breedte onbekend is', () => {
    expect(chatFigureLayout(kaart, false, 0).map).toMatchObject({ center: { lat: 52.3, lon: 5.3 }, zoom: 6 })
  })
})


// #1382: de waardelabels van een lijn (78.000 tot 85.000, vijf punten) overlapten op 360 en 390 px. Onder LABEL_WIDTH
// houdt één lijn alleen het eerste en het laatste label; meer lijnen geen. De figuur zelf blijft heel (CSV, tabel).
describe('chatFigureData: waardelabels van een lijn op een telefoon', () => {
  const tekst = ['78.000', '80.500', '82.000', '83.750', '85.000']
  const lijn = (extra = {}) => ({
    type: 'scatter', mode: 'lines+markers+text', x: ['2020', '2021', '2022', '2023', '2024'],
    y: [78000, 80500, 82000, 83750, 85000], text: tekst, textposition: 'top center', name: 'Vacatures', ...extra,
  })
  const figuur = (...data) => ({ data, layout: { title: { text: 'Vacatures' } } })

  it('houdt op 360 en 390 px alleen het label van het eerste en het laatste punt', () => {
    for (const breedte of [360, 390, LABEL_WIDTH]) {
      const [trace] = chatFigureData(figuur(lijn()), breedte)
      expect(trace.texttemplate).toEqual(['%{text}', '', '', '', '%{text}'])
      expect(trace.mode).toBe('lines+markers+text')
    }
  })

  it('houdt de waarden in de tik/hover: text en y blijven per punt staan', () => {
    const [trace] = chatFigureData(figuur(lijn()), 360)
    expect(trace.text).toEqual(tekst)
    expect(trace.y).toEqual([78000, 80500, 82000, 83750, 85000])
    expect(trace.hoverinfo).toBeUndefined()
  })

  it('haalt bij meer lijnen de labels weg, de punten en de lijnen blijven', () => {
    const data = chatFigureData(figuur(lijn(), lijn({ name: 'Ontstaan' })), 390)
    expect(data.map(t => t.mode)).toEqual(['lines+markers', 'lines+markers'])
    expect(data.map(t => t.text)).toEqual([tekst, tekst])
  })

  it('wijzigt de figuur niet: de CSV en "Toon de waarden" lezen alle waarden', () => {
    const fig = figuur(lijn())
    const voor = JSON.stringify(fig)
    chatFigureData(fig, 360)
    expect(JSON.stringify(fig)).toBe(voor)
    expect(JSON.stringify(figuurTabel(fig))).toContain('83')
  })

  it('laat staven, lijnen zonder labels en een kaart staan', () => {
    const staaf = { type: 'bar', x: ['a'], y: [1], text: ['1'] }
    const kaal = { type: 'scatter', mode: 'lines+markers', x: [1, 2], y: [1, 2] }
    const data = [staaf, kaal]
    expect(chatFigureData({ data }, 360)).toBe(data)
  })

  it('verandert boven de drempel en bij een onbekende breedte niets: zelfde traces en zelfde layout', () => {
    const fig = figuur(lijn())
    expect(chatFigureData(fig, 1280)).toBe(fig.data)
    expect(chatFigureData(fig, LABEL_WIDTH + 16)).toBe(fig.data)
    expect(chatFigureData(fig, 0)).toBe(fig.data)
    expect(chatFigureLayout(fig, false, 1280)).toEqual(chatFigureLayout(figuur(lijn()), false, 1280))
    expect(chatFigureLayout(fig, false, 1280)).not.toHaveProperty('uniformtext')
  })
})

// #1516: op een telefoon liepen lange namen van liggende staven links uit beeld en bleef 64 px plotvlak over. De figuur
// komt uit het gesprek van de audit (persona p5); de meting in Chromium staat in tests/e2e/rapport-grafiekmaat.spec.js.
describe('namen van liggende staven op een telefoon (#1516)', () => {
  const namen = STAVEN.data[0].y

  it('breekt de namen af, houdt de volle naam als tickval en geeft de figuur hoogte voor de regels', () => {
    const l = chatFigureLayout(STAVEN, false, 318)
    expect(l.yaxis.tickvals).toEqual(namen)
    expect(l.yaxis.ticktext.map(t => t.replace(/<br>/g, ' '))).toEqual(namen)
    expect(l.yaxis.ticktext.some(t => t.includes('<br>'))).toBe(true)
    // Zo kort dat bij 0,55 em per teken van 11 px, plus de rand, het plotvlak NAMEN_PLOTVLAK px houdt.
    const langste = Math.max(...l.yaxis.ticktext.flatMap(t => t.split('<br>')).map(r => r.length))
    expect(318 - 24 - 44 - langste * 11 * 0.55).toBeGreaterThanOrEqual(NAMEN_PLOTVLAK)
    expect(l.yaxis).toMatchObject({ ...STAVEN.layout.yaxis, automargin: true, tickfont: { size: 11 } })
    expect(l.height).toBeGreaterThan(STAVEN.layout.height)
    expect(figureHeight(l, 340)).toBe(l.height)
  })

  it('laat de data heel: de tik/hover toont de volle naam', () => {
    expect(chatFigureData(STAVEN, 318)).toBe(STAVEN.data)
    expect(STAVEN.data[0].hovertext[8]).toContain('Opleiding tot leraar voortgezet onderwijs van de tweede graad in Geschiedenis')
  })

  it('verandert niets vanaf TOUCH_WIDTH, bij een eigen tickkeuze of bij staande staven', () => {
    for (const breedte of [TOUCH_WIDTH, 1400]) {
      const l = chatFigureLayout(STAVEN, false, breedte)
      expect(l.yaxis).toEqual(STAVEN.layout.yaxis)
      expect(l.height).toBe(STAVEN.layout.height)
    }
    const eigen = { ...STAVEN, layout: { ...STAVEN.layout, yaxis: { ...STAVEN.layout.yaxis, tickvals: ['Engineering'] } } }
    expect(chatFigureLayout(eigen, false, 318).yaxis).toEqual(eigen.layout.yaxis)
    const staand = { data: [{ type: 'bar', x: namen, y: namen.map((_, i) => i) }], layout: {} }
    expect(chatFigureLayout(staand, false, 318)).not.toHaveProperty('yaxis')
  })

  it('laat korte namen, die al passen, zoals ze zijn', () => {
    const kort = { data: [{ type: 'bar', orientation: 'h', x: [1, 2], y: ['HU', 'UU'] }], layout: { yaxis: { automargin: true } } }
    expect(chatFigureLayout(kort, false, 318).yaxis).toEqual({ automargin: true })
  })
})

// In het donkere thema lichtte het raster dat de server in de figuur bakt (#f0f0f0) bijna wit op, feller dan de reeksen.
// De chat krijgt nu het zachte raster van het rapport (DARK_ASSEN in darkFigure.js).
describe('chatFigureLayout: raster en aslijnen in het donkere thema', () => {
  // De asstijl en het palet van create_plot (tools/plot.py: _AXIS_STYLE, _PALETTE en het grijs van een uitgelichte staaf).
  const AXIS_STYLE = { showgrid: true, gridcolor: '#f0f0f0', linecolor: '#ccc', zeroline: false }
  const REEKSEN = ['#3D68EC', '#D55E00', '#009E73', '#A855F7', '#B8860B', '#1F8FA6', '#D14B8F', '#808080']
  const figuur = () => ({
    data: [
      { type: 'bar', x: ['mbo', 'hbo'], y: [3, 4], marker: { color: REEKSEN[0] } },
      { type: 'scatter', mode: 'lines', x: ['mbo', 'hbo'], y: [1, 2], xaxis: 'x2', yaxis: 'y2', line: { color: REEKSEN[1] } },
    ],
    layout: {
      title: { text: 'Studenten per sector' },
      xaxis: { ...AXIS_STYLE, title: { text: 'Sector' } },
      yaxis: { ...AXIS_STYLE, tickformat: ',d' },
      xaxis2: { ...AXIS_STYLE },
      yaxis2: { ...AXIS_STYLE, overlaying: 'y' },
    },
  })

  // WCAG 2.2: relatieve luminantie en contrastverhouding.
  const kanaal = c => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
  const luminantie = hex => {
    const h = hex.replace('#', '')
    const vol = h.length === 3 ? [...h].map(c => c + c).join('') : h
    const [r, g, b] = [0, 2, 4].map(i => kanaal(parseInt(vol.slice(i, i + 2), 16) / 255))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const contrast = (a, b) => {
    const [l1, l2] = [luminantie(a), luminantie(b)].sort((x, y) => y - x)
    return (l1 + 0.05) / (l2 + 0.05)
  }
  const ASSEN = ['xaxis', 'yaxis', 'xaxis2', 'yaxis2']

  it('geeft elke as een raster en aslijn met hoogstens 3:1 contrast tegen de achtergrond', () => {
    const layout = chatFigureLayout(figuur(), true, 336)
    for (const as of ASSEN) {
      expect(contrast(layout[as].gridcolor, layout.paper_bgcolor), `${as}.gridcolor`).toBeLessThanOrEqual(3)
      expect(contrast(layout[as].linecolor, layout.paper_bgcolor), `${as}.linecolor`).toBeLessThanOrEqual(3)
    }
  })

  it('laat elke reeks meer contrast houden dan het raster', () => {
    const layout = chatFigureLayout(figuur(), true, 336)
    const raster = Math.max(...ASSEN.flatMap(as => [layout[as].gridcolor, layout[as].linecolor]).map(k => contrast(k, layout.paper_bgcolor)))
    for (const kleur of REEKSEN) expect(contrast(kleur, layout.paper_bgcolor), kleur).toBeGreaterThan(raster)
  })

  it('gebruikt de asstijl van het rapport en houdt de rest van elke as', () => {
    const layout = chatFigureLayout(figuur(), true, 336)
    for (const as of ASSEN) {
      expect(layout[as].gridcolor).toBe(DARK_ASSEN.gridcolor)
      expect(layout[as].linecolor).toBe(DARK_ASSEN.linecolor)
    }
    expect(layout.xaxis.title).toEqual({ text: 'Sector' })
    expect(layout.yaxis.tickformat).toBe(',d')
    expect(layout.yaxis2.overlaying).toBe('y')
    expect(layout.xaxis.showgrid).toBe(true)
    // Het rapport (DARK_FIGURE_JS) zet dezelfde asstijl, letterlijk zoals voorheen in het inline script.
    expect(DARK_FIGURE_JS).toContain(`_w(l[k],{gridcolor:'${DARK_ASSEN.gridcolor}',linecolor:'${DARK_ASSEN.linecolor}'})`)
    expect(DARK_ASSEN).toEqual({ gridcolor: '#374151', linecolor: '#4B5563' })
  })

  it('houdt het donkere raster ook op de afgebroken namen van liggende staven op een telefoon', () => {
    const lang = Array.from({ length: 6 }, (_, i) => `Hogeschool voor Toegepaste Wetenschappen en Kunsten nummer ${i + 1}`)
    const liggend = { data: [{ type: 'bar', orientation: 'h', x: lang.map((_, i) => i + 1), y: lang }], layout: { yaxis: { ...AXIS_STYLE } } }
    const layout = chatFigureLayout(liggend, true, 304)
    expect(layout.yaxis.ticktext).toBeDefined()
    expect(layout.yaxis.gridcolor).toBe(DARK_ASSEN.gridcolor)
  })

  it('laat de figuur zelf ongemoeid', () => {
    const f = figuur()
    chatFigureLayout(f, true, 336)
    expect(f).toEqual(figuur())
  })

  it('verandert in het lichte thema niets aan de assen of de rest van de layout', () => {
    const layout = chatFigureLayout(figuur(), false, 800)
    expect(layout).toEqual({
      title: { text: 'Studenten per sector' },
      xaxis: { ...AXIS_STYLE, title: { text: 'Sector' } },
      yaxis: { ...AXIS_STYLE, tickformat: ',d' },
      xaxis2: { ...AXIS_STYLE },
      yaxis2: { ...AXIS_STYLE, overlaying: 'y' },
      paper_bgcolor: '#fff',
      plot_bgcolor: '#fff',
      margin: { l: 48, r: 24, b: 40, t: 32 },
      font: { family: 'system-ui, sans-serif', size: 12, color: '#374151' },
      legend: { orientation: 'h', x: 0, xanchor: 'left', yref: 'container', y: 0, yanchor: 'bottom', bgcolor: 'rgba(255,255,255,0.8)', bordercolor: '#ddd', font: { color: '#374151' } },
      hovermode: 'closest',
      hoverdistance: 40,
      hoverlabel: { bgcolor: 'rgba(255,255,255,0.8)', bordercolor: '#ddd', font: { color: '#374151', size: 13 } },
      autosize: true,
    })
  })
})
