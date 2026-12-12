import { useEffect, useMemo, useRef, useState } from 'react'
import Plot, { preloadPlot } from '../../LazyPlot'
import KaartTerugval from '../../KaartTerugval'
import WaardenTabel from '../../WaardenTabel'
import { SectionHeader } from './shell'
import { useDarkMode } from './hooks'
import { gebiedTekst } from './vergelijking'
import { leesFiguur } from '../../../figuurJson'
import { figuurTitel } from '../../../figuurTabel'
import { useBasiskaart } from '../../../hooks/useBasiskaart'
import { useInBeeld } from '../../../hooks/useMiniatuur'
import { KAART_HOOGTE, kaartBeschrijving, kaartData, kaartLayout, kaartTabel, zonderLocatie } from './kaart-figuur'

// ─── Kaart ───────────────────────────────────────────────────────────────────

const KAART_CONFIG = { displayModeBar: false, responsive: true, scrollZoom: false }
const KAART_STIJL = { width: '100%', height: KAART_HOOGTE }
// Ruim vóór de kaart in beeld scrolt beginnen Plotly en de basiskaart te laden, zodat ze er zijn als de lezer er is.
const KAART_MARGE = '600px'

// De kaart van de regio (#906). De basiskaart komt uit de eigen bundel (basiskaart.js), want de CSP houdt cdn.plot.ly
// tegen. Tekent de kaart toch niet (Plotly geeft een fout), dan nemen een melding en de tabel haar plaats in, zoals in
// de chat (KaartTerugval, #632). Wie niet op de kaart past omdat de plaats onbekend is, staat eronder (#628, #642).
export function KaartSection({ figureJson, landelijk = false }) {
  const dark = useDarkMode()
  const figuur = useMemo(() => (figureJson ? leesFiguur(figureJson) : null), [figureJson])
  // Plotly (1,4 MB gzip) en de basiskaart laden pas als de sectie bijna in beeld is, en dan tegelijk: bovenaan Mijn
  // instelling hield het tekenen van de kaart een telefoon anders seconden vast. Eenmaal geladen blijft de kaart staan.
  const kaartRef = useRef(null)
  const inBeeld = useInBeeld(kaartRef, Boolean(figuur), { marge: KAART_MARGE, blijvend: true })
  const basiskaart = useBasiskaart(figuur?.layout?.geo, inBeeld)
  useEffect(() => {
    if (figuur && inBeeld) preloadPlot().catch(() => {})
  }, [figuur, inBeeld])
  const [mislukt, setMislukt] = useState(false)
  const layout = useMemo(() => figuur && kaartLayout(figuur.layout, dark), [figuur, dark])
  const data = useMemo(() => figuur && kaartData(figuur.data, dark), [figuur, dark])
  const tabel = useMemo(() => kaartTabel(figuur), [figuur])

  if (!figuur) return null
  const zonder = zonderLocatie(figuur)

  return (
    <>
      <SectionHeader
        title={`Locaties in ${gebiedTekst(landelijk)}`}
        subtitle={`Instellingen in ${gebiedTekst(landelijk)} (ster = eigen instelling), op benaderde plaatscoördinaten`}
      />
      <div ref={kaartRef} className="chart-card">
        {mislukt ? (
          <KaartTerugval figure={figuur} tabel={tabel} />
        ) : (
          <>
            {/* role="img" maakt de kaart één beeld met een naam (#588); de tabel eronder geeft de punten. */}
            <div role="img" aria-label={kaartBeschrijving(figuur, landelijk)} style={{ minHeight: KAART_HOOGTE }}>
              {inBeeld && basiskaart === 'klaar' && (
                <Plot
                  data={data}
                  layout={layout}
                  config={KAART_CONFIG}
                  style={KAART_STIJL}
                  useResizeHandler
                  onError={() => setMislukt(true)}
                />
              )}
            </div>
            {tabel && <WaardenTabel tabel={tabel} titel={figuurTitel(figuur.layout)} />}
          </>
        )}
        {zonder.length > 0 && (
          <p className="kaart-zonder-locatie">
            Niet op de kaart, want de plaats is onbekend: {zonder.join(', ')}.
          </p>
        )}
      </div>
    </>
  )
}
