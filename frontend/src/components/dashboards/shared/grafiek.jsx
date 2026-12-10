import { createContext, useContext, useMemo, useState } from 'react'
import { Bar, Line } from 'react-chartjs-2'
import WaardenTabel from '../../WaardenTabel'
import { figuurBeschrijving } from '../../../figuurBeschrijving'
import { figuurTabel } from '../../../figuurTabel'
import { alsFiguur, metEenheid, metOndergrens, metToelichting, waardeAsTitel } from './grafiek-figuur'

// De titel van de kaart om een grafiek heen (ChartCard); de grafiek noemt hem in haar beschrijving.
export const GrafiekTitel = createContext(null)

const SOORTEN = { line: Line, bar: Bar }

// Een kleur van een reeks als tekst; een lijst (een kleur per staaf) geeft de eerste, een functie (scriptable) niets.
function kleurTekst(waarde) {
  if (typeof waarde === 'string') return waarde
  return Array.isArray(waarde) && typeof waarde[0] === 'string' ? waarde[0] : undefined
}

// De kleur in de legenda, zoals Chart.js hem kiest: een lijn in haar lijnkleur, een staaf in haar vulkleur.
function legendaKleur(soort, dataset) {
  const rand = kleurTekst(dataset.borderColor)
  const vul = kleurTekst(dataset.backgroundColor)
  if (soort === 'line') return rand ?? vul
  return vul && vul !== 'transparent' ? vul : rand
}

// De regels van de legenda: één per reeks met een label, zoals het legenda-item van Chart.js, zodat
// `plugins.legend.labels.filter` van een grafiek (buildPeerLinesOpts: alleen de eigen lijn) dezelfde items krijgt.
export function legendaRegels(soort, data, options, isVerborgen) {
  const legenda = options?.plugins?.legend
  if (!legenda?.display) return []
  const filter = legenda.labels?.filter
  return (data?.datasets ?? [])
    .map((dataset, datasetIndex) => ({
      text: dataset.label,
      datasetIndex,
      hidden: isVerborgen(dataset),
      kleur: legendaKleur(soort, dataset),
      streep: Array.isArray(dataset.borderDash) && dataset.borderDash.length > 0,
    }))
    .filter(item => item.text != null && item.text !== '' && (!filter || filter(item, data)))
}

// De legenda als knoppen (#1364, WCAG 2.1.1): de legenda van Chart.js staat op het canvas en werkt alleen met de muis.
// Elke reeks is een knop met Tab en Enter of spatie; aria-pressed zegt of de reeks te zien is.
function GrafiekLegenda({ soort, regels, onWissel }) {
  return (
    <div className="db-legenda" role="group" aria-label="Legenda: zet een reeks aan of uit">
      {regels.map(regel => (
        <button
          key={regel.datasetIndex}
          type="button"
          className="db-legenda-knop"
          aria-pressed={regel.hidden ? 'false' : 'true'}
          onClick={() => onWissel(regel.datasetIndex)}
        >
          <span
            className={`db-legenda-kleur db-legenda-kleur--${soort === 'line' ? 'lijn' : 'staaf'}`}
            aria-hidden="true"
            style={soort === 'line'
              ? { borderTopColor: regel.kleur, borderTopStyle: regel.streep ? 'dashed' : 'solid' }
              : { background: regel.kleur }}
          />
          <span className="db-legenda-tekst">{regel.text}</span>
        </button>
      ))}
    </div>
  )
}

// Een grafiek van een dashboard (#905), zoals een figuur in de chat (PlotlyFigure.jsx): het canvas heeft al
// role="img" (react-chartjs-2) en krijgt hier zijn naam, een zin met de cijfers (#588); daaronder de waarden als
// ingeklapte tabel (#664), voor wie geen tooltip kan of wil gebruiken. `titel` gaat voor de titel van de kaart;
// `categorie` noemt de labelkolom van de tabel (anders 'Jaar' of 'Categorie'); `plugins` zijn inline-plugins van
// Chart.js. `eenheidInKop` zet de titel van de waardeas achter elke waardekolom van de tabel (#1101):
// voor een grafiek waarvan de waarden geen aantallen zijn (een procentuele verandering), want een tabel die naar een
// spreadsheet gaat houdt alleen de kopregel. Niet voor elke grafiek: een astitel is niet altijd een eenheid. Een reeks
// met `ondergrens` (een vlag per waarde) zet "ten minste" voor die waarden in de tabel (metOndergrens). `toelichting`
// ({ kolom, perLabel }) zet een tekstkolom achter de waarden van de tabel (metToelichting).
//
// Met `plugins.legend.display: true` tekent de grafiek haar legenda zelf, als knoppen boven het canvas (#1364): Chart.js
// krijgt `legend.display: false` en per reeks `hidden` uit de knop. Een reeks die verborgen begint (`hidden: true`, de
// peers in een trend, #907) begint met aria-pressed="false". Beschrijving en tabel houden elke reeks.
export function Grafiek({ soort, data, options, hoogte, titel, categorie, plugins, eenheidInKop = false, toelichting }) {
  const kaartTitel = useContext(GrafiekTitel)
  const naam = titel ?? kaartTitel
  const waardeAs = waardeAsTitel(options)
  const figuur = useMemo(() => alsFiguur(soort, data, { titel: naam, categorie, waardeAs }), [soort, data, naam, categorie, waardeAs])
  const beschrijving = useMemo(() => figuurBeschrijving(figuur), [figuur])
  const tabel = useMemo(
    () => metToelichting(metOndergrens(metEenheid(figuurTabel(figuur), eenheidInKop ? waardeAs : undefined), figuur), toelichting),
    [figuur, waardeAs, eenheidInKop, toelichting],
  )
  // Wat de gebruiker omzette, per reeks op label: een nieuwe payload (thema, jaar) houdt de keuze.
  const [omgezet, setOmgezet] = useState({})
  const eigenLegenda = Boolean(options?.plugins?.legend?.display)
  const regels = useMemo(() => {
    const isVerborgen = dataset => (dataset.label in omgezet ? omgezet[dataset.label] : Boolean(dataset.hidden))
    return eigenLegenda ? legendaRegels(soort, data, options, isVerborgen) : []
  }, [eigenLegenda, soort, data, options, omgezet])
  const grafiekData = useMemo(() => {
    if (!eigenLegenda || !data?.datasets) return data
    return {
      ...data,
      datasets: data.datasets.map(d => (d.label in omgezet ? { ...d, hidden: omgezet[d.label] } : d)),
    }
  }, [eigenLegenda, data, omgezet])
  const grafiekOpties = useMemo(() => {
    if (!eigenLegenda) return options
    return { ...options, plugins: { ...options.plugins, legend: { ...options.plugins.legend, display: false } } }
  }, [eigenLegenda, options])
  const wissel = datasetIndex => {
    const dataset = data.datasets[datasetIndex]
    setOmgezet(oud => {
      const nu = dataset.label in oud ? oud[dataset.label] : Boolean(dataset.hidden)
      return { ...oud, [dataset.label]: !nu }
    })
  }
  const Soort = SOORTEN[soort]
  return (
    <>
      {regels.length > 0 && <GrafiekLegenda soort={soort} regels={regels} onWissel={wissel} />}
      <div style={{ height: hoogte }}>
        <Soort data={grafiekData} options={grafiekOpties} plugins={plugins} aria-label={beschrijving ?? naam ?? 'Grafiek'} />
      </div>
      {tabel && <WaardenTabel tabel={tabel} titel={naam} />}
    </>
  )
}
