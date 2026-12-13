import { memo, useCallback, useMemo, useRef } from 'react'
import Plot from './LazyPlot'
import KaartTerugval from './KaartTerugval'
import WaardenTabel from './WaardenTabel'
import { chatFigureData, chatFigureLayout, figureHeight, isMapFigure } from '../figureLayout'
import { KAART_HOOGTE } from '../kaartBeeld'
import { useDarkMode } from '../hooks/useDarkMode'
import { useElementWidth } from '../hooks/useElementWidth'
import { useKaartStatus } from '../hooks/useKaartStatus'
import { useInBeeld } from '../hooks/useMiniatuur'
import { figureToCsv, figureCsvProblem, figureCsvFilename } from '../figureCsv'
import { figuurBeschrijving } from '../figuurBeschrijving'
import { figuurTabel, figuurTitel } from '../figuurTabel'
import { figuurNoten, scheidNoot } from '../figuurNoot'
import { leesFiguur } from '../figuurJson'
import { saveFile } from '../saveFile'

// Een grafiek in een antwoord, met haar CSV-download en de tabel als alternatief. Uit ChatPage.jsx gehaald (#696).

function downloadCsv(csv, filename) {
  saveFile(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }), filename)
}

const NO_TRACES = []

const PLOT_CONFIG = { responsive: true, displayModeBar: false }

// The chart's width in steps of 16 px: its title is broken again when a phone turns (#587), not
// for every pixel.
const WIDTH_STEP = 16

// react-plotly redraws when data, layout or config change by reference, and a redraw is costly. So
// everything handed to <Plot> is derived once per figure, theme and width step, not once per render.
// `voorbehoud`: de regels van het antwoord die met de CSV meegaan (voorbehoud.js, #1257); een grafiek buiten een
// antwoord (rapport, dashboard) heeft er geen.
const GEEN_VOORBEHOUD = []

export const PlotlyFigure = memo(function PlotlyFigure({ figureJson, label, voorbehoud = GEEN_VOORBEHOUD }) {
  const dark = useDarkMode()
  const [wrapRef, width] = useElementWidth(WIDTH_STEP)
  // Plotly tekent een grafiek pas als ze (bijna) in beeld komt: twee grafieken die tegelijk tekenden hielden een
  // telefoon seconden vast, ook als ze ver onder de vouw stonden. Eenmaal getekend blijft ze staan, ook als ze weer
  // uit beeld scrolt. Zonder IntersectionObserver tekent ze meteen.
  const plotRef = useRef(null)
  const inBeeld = useInBeeld(plotRef, true, { blijvend: true })
  // De afrondingsnoot als tekstregel onder de grafiek, niet in de figuur (#651).
  const { figure, noot } = useMemo(() => scheidNoot(leesFiguur(figureJson)), [figureJson])
  const isMap = Boolean(figure && isMapFigure(figure))
  const kaart = useKaartStatus(isMap)
  const layout = useMemo(() => figure && chatFigureLayout(figure, dark, width), [figure, dark, width])
  // De eigen hoogte van de layout, gelezen vóór Plotly het object krijgt (#1649). Plotly.Plots.resize (bij het monteren
  // en bij elke maatwisseling) doet `delete gd.layout.height`, en gd.layout is dit object zelf: een volgende render las
  // dan geen hoogte meer en viel terug op 340 px, met over elkaar lopende namen. 0: de figuur heeft geen eigen hoogte.
  const hoogte = useMemo(() => figureHeight(layout, 0), [layout])
  // Na zo'n resize zet Plotly de figuur op de hoogte van haar kader (de stijl hieronder); de hoogte gaat ook terug in
  // gd.layout, zodat de layout die Plotly houdt blijft zeggen wat de grafiek is.
  const gdRef = useRef(null)
  const { onInitialized: kaartGetekend } = kaart
  const onInitialized = useCallback((fig, gd) => {
    gdRef.current = gd
    kaartGetekend(fig, gd)
  }, [kaartGetekend])
  const onRelayout = useCallback(() => {
    const gd = gdRef.current
    if (hoogte > 0 && gd?.layout === layout && gd.layout.height == null) gd.layout.height = hoogte
  }, [layout, hoogte])
  // Minder waardelabels op een lijn op een telefoon (#1382); de figuur zelf (CSV, waardentabel) blijft heel.
  const data = useMemo(() => figure && chatFigureData(figure, width), [figure, width])
  // Op de regels zelf, niet op de array: die is bij elke render van het bericht nieuw. Elke regel is één tekstregel.
  const voorbehoudSleutel = voorbehoud.join('\n')
  const csv = useMemo(
    () => figure && figureToCsv(figure, voorbehoudSleutel ? voorbehoudSleutel.split('\n') : []),
    [figure, voorbehoudSleutel],
  )
  const noten = useMemo(() => figuurNoten(figure), [figure])
  const csvProblem = useMemo(() => figure && figureCsvProblem(figure), [figure])
  const beschrijving = useMemo(() => figure && figuurBeschrijving(figure), [figure])
  const tabel = useMemo(() => figuurTabel(figure), [figure])
  if (!figure) return null
  // Een kaart die niet getekend is, heet niet "Kaart aangemaakt" (#632): de melding en de tabel nemen haar plaats in.
  const kaartMislukt = isMap && kaart.status === 'mislukt'
  const plotStijl = { width: '100%', height: isMap ? KAART_HOOGTE : hoogte || 340 }
  return (
    <div ref={wrapRef} style={{ margin: '8px 0', position: 'relative' }} className="plotly-figure-wrap">
      {label && <div style={{ fontSize: 'var(--font-klein)', color: 'var(--gray-500)', marginBottom: 4 }}>{kaartMislukt ? 'Kaart niet getekend' : label}</div>}
      {kaartMislukt && <KaartTerugval figure={figure} />}
      {csvProblem && (
        <div role="alert" style={{ fontSize: 'var(--font-klein)', color: 'var(--danger, #b42318)', marginBottom: 4 }}>
          Deze grafiek is niet te exporteren: {csvProblem}. Controleer de cijfers in het antwoord.
        </div>
      )}
      {csv && (
        <button type="button"
          className="csv-download-btn"
          title="Download als CSV"
          onClick={() => downloadCsv(csv, figureCsvFilename(figure, label || 'data'))}
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ width: 14, height: 14 }}>
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="7 10 12 15 17 10" /><line x1="12" y1="15" x2="12" y2="3" />
          </svg>
          CSV
        </button>
      )}
      {/* The chart's accessible name (#588), on the chart only: role="img" makes its children
          presentational, and the CSV button above must stay a button. */}
      <div ref={plotRef} hidden={kaartMislukt} {...(beschrijving && { role: 'img', 'aria-label': beschrijving })}>
        {/* De hoogte uit de chatlayout: op een telefoon groeit een liggende staafgrafiek met haar afgebroken namen (#1516).
            Buiten beeld een lege plaats van dezelfde hoogte, zodat de pagina niet verspringt als de grafiek tekent. */}
        {inBeeld ? (
          <Plot
            data={data || NO_TRACES}
            layout={layout}
            config={PLOT_CONFIG}
            useResizeHandler
            onInitialized={onInitialized}
            onRelayout={onRelayout}
            onError={kaart.onError}
            style={plotStijl}
          />
        ) : (
          <div className="plotly-figure-plaats" style={plotStijl} />
        )}
      </div>
      {noot && <p className="figuur-noot">{noot}</p>}
      {/* Trendbreuk, grafiekregel, ondergrens (#1261, #1262, #1264): elke noot een eigen regel, als tekst. */}
      {noten.map(n => <p key={n} className="figuur-noot">{n}</p>)}
      {/* Een kaart die niet getekend is, toont haar tabel al in KaartTerugval. */}
      {tabel && !kaartMislukt && <WaardenTabel tabel={tabel} titel={figuurTitel(figure.layout)} />}
    </div>
  )
})
