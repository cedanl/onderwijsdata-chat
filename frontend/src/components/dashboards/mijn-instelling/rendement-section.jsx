import { useMemo } from 'react'
import TabelScroll from '../../TabelScroll'
import { CHART_COLORS } from '../../../constants'
import { Kort, SectionHeader, ChartCard, Grafiek, fmt, fmtProcent, darkColors, afgekapteAs, benchmarkColor, oordeelKleur, WeggelatenNoot } from '../shared/index'
import { asJaar, jaarLabel } from '../../../schooljaar'
import { useBronAan } from '../../../bronnenAan'
import { bronNaam } from '../../../bronnenLijst'

// Een cohortmaat heet niet "rendement" als er geen cohortmaat staat (#1135): bij hbo en wo is dit de kop boven de reden.
export const DIPLOMA_COHORTEN = "Diploma's per cohort"

const NOOT = { fontSize: '12.5px', color: 'var(--muted-text)' }
const pct = v => Math.round(v * 1000) / 10
// Een cohort heet naar het jaar van zijn eerstejaars: een schooljaar (#904); het soort komt uit de payload, net als
// dat van het diplomajaar.
const cohortJaar = (data, jaar) => jaarLabel(jaar, data?.perioden?.cohorten)
const diplomaJaar = (data, jaar) => jaarLabel(jaar, data?.perioden?.gediplomeerden)

// Mbo: diploma's na drie jaar per eerstejaars, met de definitie en wat niet meetelt uit de payload, zoals het rapport
// (#736, #743). Hbo en wo krijgen geen rendement, alleen de reden (`geen_rendement`, #898).

// De drie indicatoren van DUO's jaardocument mbo (#1537), in de volgorde van de payload (tools/mbo_indicatoren.py).
export const JAARDOCUMENT_MATEN = [
  ['jaarresultaat', 'Jaarresultaat'],
  ['diplomaresultaat', 'Diplomaresultaat'],
  ['nieuwe_vsv', "Nieuwe vsv'ers"],
]

// De vergelijkingsgroep van DUO is landelijk: alle roc's of alle beroepscolleges, niet de regionale groep van het
// dashboard. "roc's (ROC en ROCV)" wordt "Alle roc's".
export function jaardocumentGroep(jaardocument) {
  const omschrijving = jaardocument?.vergelijkingsgroep?.omschrijving
  return omschrijving ? `Alle ${omschrijving.replace(/\s*\(.*\)\s*$/, '')}` : 'Vergelijkingsgroep'
}

const procentpunt = v => `${v > 0 ? '+' : v < 0 ? '−' : ''}${fmtProcent(Math.abs(v))} procentpunt`

// Eén indicator van het laatste schooljaar: de waarde, die van de landelijke groep en het verschil in procentpunt,
// zonder kleur als oordeel. De definitie en de bron uit de payload staan ingeklapt in de tegel, zodat de rij niet
// hoger wordt dan de tegel "Cohort".
function JaardocumentTegel({ jaardocument, sleutel, naam }) {
  const regel = jaardocument[sleutel]?.at(-1)
  if (!regel) return null
  const bron = jaardocument.bron || {}
  const bronTekst = [bron.naam, bron.editie && `editie ${bron.editie}`, bron.peildatum && `peildatum ${bron.peildatum}`].filter(Boolean).join(', ')
  return (
    <div className="kpi-card" data-testid={`jaardocument-${sleutel}`}>
      <div className="kpi-label">{naam} {regel.schooljaar}{regel.voorlopig ? ' (voorlopig)' : ''}</div>
      <div className="kpi-value">{regel.instelling == null ? '—' : `${fmtProcent(regel.instelling)}%`}</div>
      {regel.instelling == null && <div className="kpi-sub">DUO gaf voor dit jaar geen cijfer</div>}
      {regel.vergelijkingsgroep != null && (
        <div className="kpi-sub">{jaardocumentGroep(jaardocument)} (landelijk): {fmtProcent(regel.vergelijkingsgroep)}%</div>
      )}
      {regel.verschil_procentpunt != null && <div className="kpi-sub">Verschil {procentpunt(regel.verschil_procentpunt)}</div>}
      <details className="kpi-uitleg">
        <summary>Definitie en bron</summary>
        <p>{jaardocument.definities?.[sleutel]}</p>
        {bronTekst && <p>Bron: {bronTekst}.</p>}
      </details>
    </div>
  )
}

function RendementKpis({ data, dark }) {
  const entries = Object.entries(data.rendement_per_jaar || {}).sort((a, b) => Number(b[0]) - Number(a[0]))
  const latest = entries[0]
  const prev = entries[1]
  const delta = latest && prev ? pct(latest[1]) - pct(prev[1]) : null
  const termijn = data.definitie?.termijn
  const cohort = latest && data.pseudo_cohorten?.find(c => String(c.instroom_jaar) === latest[0])
  const jaardocument = data.jaardocument
  // De tegel "Instroom" van het laatste cohort viel weg (#1509): hij herhaalde de Eerstejaars van de Kerncijfers. Op
  // zijn plek staan bij het mbo de drie indicatoren van het jaardocument (#1537), in dezelfde rij als "Cohort".
  if (!latest && !jaardocument) return null
  return (
    <div className="kpi-grid">
      {latest && (
        <div className="kpi-card">
          <div className="kpi-label">Cohort {cohortJaar(data, latest[0])}</div>
          <div className="kpi-value">{fmt(pct(latest[1]))}%</div>
          <div className="kpi-sub">
            {cohort ? `${fmt(cohort[`gediplomeerden_t${termijn}`])} diploma's in ${diplomaJaar(data, Number(latest[0]) + termijn)} / ${fmt(cohort.instroom)} eerstejaars` : `diploma's na ${termijn} jaar per eerstejaars`}
          </div>
          {delta != null && <div className="kpi-sub" style={{ color: oordeelKleur(delta >= 0 ? 'goed' : 'slecht', dark) }}>{delta >= 0 ? '+' : ''}{fmt(Math.round(delta * 10) / 10)} procentpunt ten opzichte van {cohortJaar(data, prev[0])}</div>}
        </div>
      )}
      {jaardocument && JAARDOCUMENT_MATEN.map(([sleutel, naam]) => (
        <JaardocumentTegel key={sleutel} jaardocument={jaardocument} sleutel={sleutel} naam={naam} />
      ))}
    </div>
  )
}

// Wat de verhouding telt en wat niet, vóór de cijfers: ook zonder één cohort staat de uitleg er.
function RendementDefinitie({ definitie }) {
  if (!definitie?.definitie) return null
  return (
    <div className="dashboard-noot" role="note" style={{ ...NOOT, margin: '0 0 16px' }}>
      <p style={{ margin: '0 0 4px' }}><strong>Definitie:</strong> {definitie.definitie}</p>
      {definitie.niet_meegeteld && <p style={{ margin: '0 0 4px' }}><strong>Niet meegeteld:</strong> {definitie.niet_meegeteld}.</p>}
      {definitie.wel_meegeteld && <p style={{ margin: 0 }}><strong>Wel meegeteld:</strong> {definitie.wel_meegeteld}.</p>}
    </div>
  )
}

// {cohort: reden} van de instelling, of {peer: {cohort: reden}}, als [{ reden, namen }]: per reden de cohorten, of de
// peers met hun cohorten. Zo noemt het dashboard elk cohort dat afviel (#898), in plaats van het weg te laten.
export function weggelatenPerReden(weggelaten, peers = false, jaar = String) {
  const per = new Map()
  const voeg = (reden, naam) => per.set(reden, [...(per.get(reden) || []), naam])
  for (const [sleutel, waarde] of Object.entries(weggelaten || {})) {
    if (!peers) { voeg(waarde, jaar(sleutel)); continue }
    const cohorten = new Map()
    for (const [cohort, reden] of Object.entries(waarde)) cohorten.set(reden, [...(cohorten.get(reden) || []), jaar(cohort)])
    for (const [reden, jaren] of cohorten) voeg(reden, `${sleutel} (${jaren.join(', ')})`)
  }
  return [...per].map(([reden, namen]) => ({ reden, namen }))
}

function WeggelatenNoten({ weggelaten, peers, label, jaar }) {
  return weggelatenPerReden(weggelaten, peers, jaar).map(({ reden, namen }) => (
    <WeggelatenNoot key={reden} namen={namen} reden={label ? `${label}: ${reden}` : reden} />
  ))
}

function RendementTrendChart({ data, instelling, dark }) {
  const { tick, grid, label } = darkColors(dark)
  const { rendement_per_jaar: rendementPerJaar, benchmark_rendement: benchmarkRendement, peers_rendement: peersRendement } = data
  // De kop noemt de groep met aantal en terugval; de legenda alleen de groep (#951: daar stond de hele kop).
  const benchmarkLabel = data.benchmark_label || 'Gemiddelde vergelijkingsgroep'
  const legendaLabel = data.benchmark_populatie ? `Gemiddelde ${data.benchmark_populatie}` : benchmarkLabel
  const nPerJaar = data.benchmark_n_per_jaar
  const soort = data.perioden?.cohorten
  const chartData = useMemo(() => {
    if (!rendementPerJaar || Object.keys(rendementPerJaar).length < 2) return null
    const jaren = [...new Set([
      ...Object.keys(rendementPerJaar),
      ...Object.keys(benchmarkRendement || {}),
    ])].sort((a, b) => a.localeCompare(b, 'nl'))

    const datasets = [{
      label: instelling,
      data: jaren.map(j => rendementPerJaar[j] != null ? pct(rendementPerJaar[j]) : null),
      borderColor: CHART_COLORS[0],
      backgroundColor: CHART_COLORS[0] + '33',
      borderWidth: 3, tension: 0.3, spanGaps: true,
    }]

    if (benchmarkRendement && Object.keys(benchmarkRendement).length > 0) {
      datasets.push({
        label: legendaLabel,
        data: jaren.map(j => benchmarkRendement[j] != null ? pct(benchmarkRendement[j]) : null),
        aantalPeers: jaren.map(j => nPerJaar?.[j] ?? null),
        borderColor: benchmarkColor(dark), backgroundColor: benchmarkColor(dark) + '33',
        borderWidth: 2, borderDash: [5, 4], tension: 0.3, spanGaps: true,
      })
    }

    if (peersRendement) {
      Object.entries(peersRendement).forEach(([naam, rend], i) => {
        datasets.push({
          label: naam,
          data: jaren.map(j => rend[j] != null ? pct(rend[j]) : null),
          borderColor: CHART_COLORS[(i + 2) % CHART_COLORS.length],
          borderWidth: 1, tension: 0.3, spanGaps: true, hidden: true,
        })
      })
    }

    return { labels: jaren.map(j => asJaar(j, soort)), datasets }
  }, [rendementPerJaar, benchmarkRendement, peersRendement, legendaLabel, nPerJaar, instelling, soort, dark])

  if (!chartData) return null
  const peers = n => (n == null ? '' : ` (${n} ${n === 1 ? 'instelling' : 'instellingen'})`)
  return (
    <ChartCard title={`${data.definitie?.naam || 'Diploma\'s per eerstejaars'} over tijd`} subtitle={`Per cohort — eigen instelling tegenover ${benchmarkLabel}`}>
      <Grafiek soort="line" data={chartData} hoogte={280} options={{
          responsive: true, maintainAspectRatio: false,
          plugins: {
            legend: {
              display: true, position: 'top', labels: { color: label, boxWidth: 14 },
            },
            tooltip: { callbacks: { label: ctx => ` ${ctx.dataset.label}: ${fmt(ctx.raw)}%${peers(ctx.dataset.aantalPeers?.[ctx.dataIndex])}` } },
          },
          scales: {
            x: { grid: { display: false }, ticks: { color: tick } },
            y: afgekapteAs({ grid: { color: grid }, ticks: { color: tick, callback: v => `${fmt(v)}%` } }, chartData.datasets, tick),
          },
        }} />
    </ChartCard>
  )
}

const _T = ['gediplomeerden_t3', 'gediplomeerden_t4', 'gediplomeerden_t5']

// Een cohort met meer gediplomeerden dan instroom of zonder enig diplomajaar laat de tabel weg, en zegt welke (#902).
// Een ontbrekend diplomajaar is null: '—', geen 0.
export function verdeelCohorten(cohorten) {
  const rows = []
  const teVeel = []
  const zonderDiploma = []
  for (const c of cohorten || []) {
    const bekend = _T.map(t => c[t]).filter(v => v != null)
    const binnenInstroom = bekend.some(v => v > 0 && v <= c.instroom)
    if (!bekend.length) zonderDiploma.push(c.instroom_jaar)
    else if (!binnenInstroom && bekend.some(v => v > c.instroom)) teVeel.push(c.instroom_jaar)
    else rows.push(c)
  }
  return { rows, teVeel, zonderDiploma }
}

// De kolommen zijn alle diploma's van de instelling in het jaar 3, 4 en 5 jaar na het cohort, niet die van het cohort
// zelf (#1542): daarom zegt de kop "jaar later" en staat het diplomajaar klein onder het getal.
const COHORT_TABEL_ONDERTITEL = "Per cohort de eerstejaars, en alle mbo-diploma's van de instelling in het jaar 3, 4 en 5 jaar later. Die diploma's zijn niet alleen van dit cohort: een later jaar kan lager zijn, en hetzelfde diplomajaar staat bij meer cohorten."
// Eén groepskop boven de drie termijnen: zo leest een schermlezer bij elk getal "alle diploma's van de instelling" en
// de termijn, en blijft de kop op een telefoon smal.
const GROEPSKOP = "Alle diploma's van de instelling"
const TERMIJNKOPPEN = ['3 jaar later', '4 jaar later', '5 jaar later']

// Ook als geen cohort overblijft, zegt de tabel welke er afvielen: de noten staan dan zonder kaart (#898).
export function CohortenTable({ data, dark }) {
  const cohorten = data?.pseudo_cohorten
  if (!cohorten?.length) return null
  const { rows, teVeel, zonderDiploma } = verdeelCohorten(cohorten)
  const { tick } = darkColors(dark)
  const jaar = j => cohortJaar(data, j)
  const noten = (
    <>
      <WeggelatenNoot namen={teVeel.map(jaar)} reden="meer gediplomeerden dan instroom, dus geen cohortmaat" />
      <WeggelatenNoot namen={zonderDiploma.map(jaar)} reden="nog geen diplomajaar na 3, 4 of 5 jaar" />
    </>
  )
  if (!rows.length) return <div style={NOOT}>{noten}</div>
  return (
    <ChartCard title="Eerstejaars en diploma's per cohort" subtitle={COHORT_TABEL_ONDERTITEL}>
      <TabelScroll label="Eerstejaars en diploma's per cohort" style={{ width: '100%', borderCollapse: 'collapse', fontSize: '.85rem', color: tick }}>
        <caption className="sr-only">{COHORT_TABEL_ONDERTITEL}</caption>
        <thead>
          <tr>
            <th scope="col" rowSpan={2} style={{ textAlign: 'left', padding: '6px 8px', verticalAlign: 'bottom', borderBottom: '2px solid var(--gray-200)' }}>Cohort</th>
            <th scope="col" rowSpan={2} style={{ textAlign: 'right', padding: '6px 8px', verticalAlign: 'bottom', borderBottom: '2px solid var(--gray-200)' }}>Eerstejaars</th>
            <th scope="colgroup" colSpan={3} style={{ textAlign: 'center', padding: '6px 8px 2px', borderBottom: '1px solid var(--gray-200)' }}>{GROEPSKOP}</th>
          </tr>
          <tr style={{ borderBottom: '2px solid var(--gray-200)' }}>
            {TERMIJNKOPPEN.map(kop => <th key={kop} scope="col" style={{ textAlign: 'right', padding: '4px 8px 6px' }}>{kop}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map(c => (
            <tr key={c.instroom_jaar} style={{ borderBottom: '1px solid var(--gray-100)' }}>
              <td style={{ padding: '5px 8px' }}>{jaar(c.instroom_jaar)}</td>
              <td style={{ textAlign: 'right', padding: '5px 8px' }}>{fmt(c.instroom)}</td>
              {_T.map(t => (
                <td key={t} style={{ textAlign: 'right', padding: '5px 8px' }}>
                  {fmt(c[t])}
                  {c[t] != null && <span className="cohort-diplomajaar">in {asJaar(Number(c.instroom_jaar) + Number(t.at(-1)), data?.perioden?.gediplomeerden)}</span>}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </TabelScroll>
      {noten}
    </ChartCard>
  )
}

// Hbo en wo: geen lege sectie, één noot waarom er geen rendement staat en waar het wel kan (#898). Staat de
// Studiekeuzedatabase aan, dan wijst de noot naar het dashboard Opleidingen, met deze instelling (#1511, #1071).
function GeenRendement({ reden, instelling }) {
  const studiekeuze = useBronAan('studiekeuze')
  const href = `/dashboards?id=__builtin_opleidingen__${instelling ? `&instelling=${encodeURIComponent(instelling)}` : ''}`
  return (
    <>
      <SectionHeader title={DIPLOMA_COHORTEN} />
      <p className="dashboard-noot" role="note" style={{ ...NOOT, margin: '0 0 16px' }}>{reden}</p>
      {studiekeuze && (
        <p className="dashboard-noot" style={{ ...NOOT, margin: '0 0 16px' }}>
          Het diplomarendement per opleiding staat op het dashboard <a href={href} style={{ color: 'var(--accent-text)', textDecoration: 'underline' }}>Opleidingen</a>. Dat komt uit
          {' '}{bronNaam('lcsk')} en is een andere maat: per opleiding, niet per instelling.
        </p>
      )}
    </>
  )
}

// De ondertitel van de cohortmaat. Met het jaardocument (#1537) zegt één bijzin dat jaar- en diplomaresultaat van DUO
// ernaast een andere maat zijn, met een andere, landelijke vergelijkingsgroep.
export function rendementOndertitel(data) {
  const basis = `Een ruwe verhouding per cohort, geen cohortrendement; vergeleken met ${data.benchmark_populatie || 'de vergelijkingsgroep'}`
  if (!data.jaardocument) return basis
  return `${basis}. Het jaarresultaat en diplomaresultaat van DUO ernaast zijn een andere maat, vergeleken met ${jaardocumentGroep(data.jaardocument).toLowerCase()} in Nederland`
}

export function RendementSection({ data, instelling, dark }) {
  if (!data?.gevonden) return null
  if (data.geen_rendement) return <GeenRendement reden={data.geen_rendement} instelling={instelling} />
  const naam = data.definitie?.naam || DIPLOMA_COHORTEN
  return (
    <>
      {/* De tegel van het laatste cohort, met kop, definitie en weggelaten cohorten, staat ook in de korte afdruk (#1540). */}
      <Kort>
        <SectionHeader title={naam} subtitle={rendementOndertitel(data)} />
        <RendementDefinitie definitie={data.definitie} />
        <RendementKpis data={data} dark={dark} />
        <div style={NOOT}><WeggelatenNoten weggelaten={data.weggelaten} jaar={j => cohortJaar(data, j)} /></div>
      </Kort>
      <RendementTrendChart data={data} instelling={instelling} dark={dark} />
      <div style={NOOT}><WeggelatenNoten weggelaten={data.peers_weggelaten} peers label="niet in het gemiddelde van de vergelijkingsgroep" jaar={j => cohortJaar(data, j)} /></div>
      <CohortenTable data={data} dark={dark} />
    </>
  )
}
