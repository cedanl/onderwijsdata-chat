import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { fetchBronActualiteit } from '../api'
import { useDocumentTitle, pageTitle } from '../hooks/useDocumentTitle'
import TabelScroll from '../components/TabelScroll'

// Hoe actueel elke bron is (#1266), uit /api/bronactualiteit (core/bronactualiteit_overzicht.py). De pagina rekent niets
// zelf uit: geen datum uit de frequentie, geen omgerekende datum. Wat de server niet weet, staat er als "onbekend". Een
// verwachte volgende editie staat er alleen met de bron die haar noemt; zonder die bron is ze "onbekend".
// De datums zijn de stand van de catalogus bij de laatste controle, niet live bij de bron opgevraagd (#1420): de pagina
// toont daarom per dataset de controledatum (gecontroleerd_op) en per bron de oudste daarvan.
// Onder de lijst staat per bron hoeveel datasets er buiten vallen en waarom (#1635), zodat de lijst en de telling op
// de startpagina (/api/catalog/counts) sluiten: gearchiveerde CBS-tabellen en datasets met een eigen tool.
export const TITEL = 'Actualiteit van de bronnen'
export const ONBEKEND = 'onbekend'
const PER_DATASET = 'verschilt per dataset'
// Als de server geen uitleg stuurt: dezelfde strekking als de uitleg van /api/bronactualiteit.
export const UITLEG_TERUGVAL = 'Uit de catalogus van de app, niet live bij de bron opgevraagd: de stand bij de laatste controle. '
  + 'Gearchiveerde CBS-tabellen en datasets die de chat via een eigen tool opvraagt, staan niet in de lijst.'

const tekst = waarde => (typeof waarde === 'string' && waarde.trim() ? waarde : ONBEKEND)
const isDag = waarde => typeof waarde === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(waarde)
const isLink = url => typeof url === 'string' && /^https:\/\//i.test(url)

// Een datum zoals de bron hem geeft (jjjj-mm-dd), niet omgerekend: zo staat er nooit een andere dag dan in de bron.
function Datum({ waarde }) {
  const dag = tekst(waarde)
  return isDag(dag) ? <time dateTime={dag}>{dag}</time> : dag
}

function Status({ waarde }) {
  const status = tekst(waarde)
  const soort = status.includes('voorlopig') ? 'voorlopig' : status === 'definitief' ? 'definitief' : 'onbekend'
  return <span className={`bronact-status bronact-status--${soort}`}>{status}</span>
}

// De verwachte volgende editie met haar bron; zonder bron telt ze niet.
function Verwacht({ item }) {
  const verwacht = tekst(item.verwachte_volgende_editie)
  const bron = tekst(item.verwachte_volgende_editie_bron)
  if (verwacht === PER_DATASET) return PER_DATASET
  if (verwacht === ONBEKEND || bron === ONBEKEND) return ONBEKEND
  const url = item.verwachte_volgende_editie_url
  return (
    <>
      {verwacht}{' '}
      <span className="bronact-verwacht-bron">
        (bron: {isLink(url) ? <a href={url} target="_blank" rel="noreferrer">{bron}</a> : bron})
      </span>
    </>
  )
}

const BEREIKBAAR = {
  bereikbaar: 'ja, de bron antwoordt',
  'niet bereikbaar': 'nee, de bron antwoordt nu niet',
}

// De leeftijd van de UWV-stand, dezelfde tekst als op de dashboards en in de chat (#1219, ouderdom_tekst).
function Ouderdom({ ouderdom }) {
  const leeftijd = tekst(ouderdom?.tekst)
  if (leeftijd === ONBEKEND) return ONBEKEND
  return <>{leeftijd} oud{ouderdom.verouderd && <span className="bronact-verouderd"> (verouderd)</span>}</>
}

// De oudste controledatum van de datasets van een bron (jjjj-mm-dd sorteert als tekst); zonder datum undefined.
function oudsteControle(bron) {
  const dagen = (Array.isArray(bron.datasets) ? bron.datasets : []).map(d => d?.gecontroleerd_op).filter(isDag)
  return dagen.length ? dagen.reduce((a, b) => (b < a ? b : a)) : undefined
}

function Kern({ bron }) {
  const rijen = [
    ['Laatste periode of editie', tekst(bron.laatste_periode)],
    ['Laatste wijziging', <Datum key="d" waarde={bron.laatste_wijziging} />],
    ['Gecontroleerd op', <Datum key="g" waarde={oudsteControle(bron)} />],
    ['Status', <Status key="s" waarde={bron.status} />],
    ['Frequentie', tekst(bron.frequentie)],
    ['Verwachte volgende editie', <Verwacht key="v" item={bron} />],
    ['Bereikbaar', BEREIKBAAR[bron.bereikbaar] || ONBEKEND],
    ...(bron.ouderdom ? [['Leeftijd van de stand', <Ouderdom key="o" ouderdom={bron.ouderdom} />]] : []),
  ]
  return (
    <dl className="bronact-kern">
      {rijen.map(([kop, waarde]) => (
        <div key={kop}><dt>{kop}</dt><dd>{waarde}</dd></div>
      ))}
    </dl>
  )
}

function Datasets({ bron }) {
  const datasets = Array.isArray(bron.datasets) ? bron.datasets : []
  if (!datasets.length) return null
  return (
    <details className="bronact-datasets">
      <summary>Per dataset ({datasets.length})</summary>
      <TabelScroll label={`Datasets van ${bron.naam}`} className="bronact-tabel">
        <thead>
          <tr>
            <th scope="col">Dataset</th>
            <th scope="col">Laatste periode of editie</th>
            <th scope="col">Laatste wijziging</th>
            <th scope="col">Gecontroleerd op</th>
            <th scope="col">Status</th>
            <th scope="col">Frequentie</th>
            <th scope="col">Verwachte volgende editie</th>
          </tr>
        </thead>
        <tbody>
          {datasets.map(d => (
            <tr key={d.id}>
              <th scope="row">
                {isLink(d.url) ? <a href={d.url} target="_blank" rel="noreferrer">{tekst(d.titel)}</a> : tekst(d.titel)}
                <span className="bronact-id">{tekst(d.id)}</span>
              </th>
              <td>{tekst(d.laatste_periode)}</td>
              <td><Datum waarde={d.laatste_wijziging} /></td>
              <td><Datum waarde={d.gecontroleerd_op} /></td>
              <td><Status waarde={d.status} /></td>
              <td>{tekst(d.frequentie)}</td>
              <td><Verwacht item={d} /></td>
            </tr>
          ))}
        </tbody>
      </TabelScroll>
    </details>
  )
}

const aantal = waarde => (Number.isInteger(waarde) && waarde > 0 ? waarde : 0)

// Wat buiten de lijst valt en waarom; niets als er niets buiten valt.
function BuitenDeLijst({ bron }) {
  const gearchiveerd = aantal(bron.aantal_gearchiveerd)
  const viaTool = aantal(bron.aantal_via_eigen_tool)
  if (!gearchiveerd && !viaTool) return null
  const zinnen = []
  if (gearchiveerd) {
    zinnen.push(gearchiveerd === 1
      ? '1 gearchiveerde tabel is niet opgenomen: die krijgt geen nieuwe cijfers meer, de chat kan haar nog wel laden.'
      : `${gearchiveerd} gearchiveerde tabellen zijn niet opgenomen: ze krijgen geen nieuwe cijfers meer, de chat kan ze nog wel laden.`)
  }
  if (viaTool) {
    zinnen.push(viaTool === 1
      ? '1 dataset loopt via een eigen tool en staat niet in deze lijst.'
      : `${viaTool} datasets lopen via een eigen tool en staan niet in deze lijst.`)
  }
  const totaal = aantal(bron.aantal_totaal)
  if (totaal) zinnen.push(`Samen ${totaal} ${totaal === 1 ? 'dataset' : 'datasets'} die de chat kan opvragen.`)
  return <p className="bronact-buiten">{zinnen.join(' ')}</p>
}

function Bron({ bron }) {
  const kop = `bronact-${bron.bron}`
  return (
    <section className="bronact-bron" aria-labelledby={kop}>
      <h2 id={kop}>{bron.naam} <span className="bronact-bron-titel">{bron.titel}</span></h2>
      {bron.melding && <p className="bronact-melding">{bron.melding}</p>}
      <Kern bron={bron} />
      <Datasets bron={bron} />
      <BuitenDeLijst bron={bron} />
    </section>
  )
}

export default function BronActualiteitPage() {
  useDocumentTitle(pageTitle(TITEL))
  const [stand, setStand] = useState({ bronnen: null, uitleg: null, fout: false })
  const laad = useCallback(() => {
    setStand({ bronnen: null, uitleg: null, fout: false })
    fetchBronActualiteit()
      .then(data => setStand({
        bronnen: Array.isArray(data?.bronnen) ? data.bronnen : [],
        uitleg: typeof data?.uitleg === 'string' && data.uitleg.trim() ? data.uitleg : null,
        fout: false,
      }))
      .catch(() => setStand({ bronnen: null, uitleg: null, fout: true }))
  }, [])
  useEffect(() => { laad() }, [laad])

  return (
    <article className="bronact-page">
      <h1>{TITEL}</h1>
      <p className="bronact-lead">
        Per bron en dataset: de laatste periode of editie, de laatste wijziging, of de cijfers voorlopig of definitief
        zijn en hoe vaak er nieuwe komen. Dat is de stand van de catalogus van de app bij de laatste controle, niet live
        bij de bron opgevraagd; de kolom &ldquo;Gecontroleerd op&rdquo; noemt die controle. Een verwachte volgende editie staat er alleen als de
        bron die zelf noemt, met die bron erbij. De app raadt geen datum. Wat niet bekend is, staat er als
        &ldquo;onbekend&rdquo;.
      </p>
      {stand.fout && (
        <div className="bronact-fout" role="alert">
          <p>De actualiteit van de bronnen kon niet worden opgehaald.</p>
          <button type="button" className="message-continue" onClick={laad}>Opnieuw proberen</button>
        </div>
      )}
      {!stand.fout && stand.bronnen === null && <p role="status">De actualiteit wordt geladen…</p>}
      {stand.bronnen && <p className="bronact-uitleg">{stand.uitleg || UITLEG_TERUGVAL}</p>}
      {stand.bronnen?.map(bron => <Bron key={bron.bron} bron={bron} />)}
      <p className="bronact-voet">
        <Link to="/" className="notfound-link">Terug naar de startpagina</Link>
      </p>
    </article>
  )
}
