import { useMemo } from 'react'
import TabelScroll from '../../TabelScroll'
import {
  useArbeidsmarktmatchDashboardData, useRegioDashboardData,
  useDarkMode, DashboardShell, Kort, SectionHeader, RegioBadges,
  RoaSection, PrognoseSection, VacatureSection,
  darkColors, horizontalBarOpts, staafHoogte, SECTOR_LABELS, ChartCard, Grafiek, oordeelKleur,
  DashboardSources, bronnenVan, bronBadge, buildSupplyDemandData, WeggelatenNoot, OndergrensCategorieen,
  NietGeladen, DeelLading, gatenVan, VacatureBron, MatchDuiding, cbsBron, jarenTekst, fmt,
  MatchVerhoudingChart, MatchWeggelaten, MATCH_OORDEEL, MATCH_LABELS, MATCH_GRAFIEK_VANAF,
} from '../shared/index'
import { AANSLUITING_ARBEIDSMARKT } from '../../../dashboardNamen'

// Van /api/dashboard/regio toont dit dashboard alleen de vacatures (CBS 83599NED, #1225) en de ROA-onderdelen en
// -bronnen; de DUO-gaten en -bronnen daarvan horen bij mijn instelling.
const REGIO_BRONNEN = ['CBS', 'ROA']

function MatchTegels({ entries, dark }) {
  return (
    <div className="kpi-grid">
      {entries.map(([sector, score]) => (
        <div key={sector} className="kpi-card">
          <div className="kpi-label">{SECTOR_LABELS[sector] || sector}</div>
          <div className="kpi-value" style={{ color: MATCH_OORDEEL[score] ? oordeelKleur(MATCH_OORDEEL[score], dark) : 'inherit', fontSize: '1rem' }}>
            {MATCH_LABELS[score] || score}
          </div>
        </div>
      ))}
    </div>
  )
}

// De labels zijn een indicatie (#900, #1225): daarom de bronregel met de kwartalen van CBS erboven en eronder wat de
// drie labels betekenen, met de drempel, de jaren en de koppeltabel uit de payload. Vanaf
// MATCH_GRAFIEK_VANAF sectoren staat de match als staafgrafiek van `match_verhouding` met de drempels als lijn (#949);
// zonder verhoudingen (een oudere payload) blijven het tegels. Een sector zonder label staat met zijn reden eronder
// (`weggelaten`, #952: te weinig gediplomeerden, geen bedrijfstak in de koppeltabel); een payload zonder redenen noemt
// de koppeling.
export function MatchScoreSection({ matchScore, verhouding, weggelaten, duiding, dark }) {
  if (!matchScore) return null
  const entries = Object.entries(matchScore).filter(([, v]) => v != null)
  if (entries.length === 0) return null
  const zonderScore = Object.keys(matchScore).filter(s => matchScore[s] == null).map(s => SECTOR_LABELS[s] || s)
  const alsGrafiek = entries.length >= MATCH_GRAFIEK_VANAF && entries.some(([s]) => typeof verhouding?.[s] === 'number')
  return (
    <>
      <SectionHeader title={AANSLUITING_ARBEIDSMARKT} subtitle="Indicatie per sector: aandeel in de vacatures tegenover aandeel in de gediplomeerden" />
      {duiding && <VacatureBron periode={duiding.vacatures?.periode} voorlopig={duiding.vacatures?.voorlopig} gemiddelde ouderdomMaanden={duiding.peildatum_ouderdom_maanden} verouderd={duiding.verouderd} />}
      {alsGrafiek
        ? <MatchVerhoudingChart matchScore={matchScore} verhouding={verhouding} drempel={duiding?.drempel} dark={dark} />
        : <MatchTegels entries={entries} dark={dark} />}
      {weggelaten
        ? <MatchWeggelaten weggelaten={weggelaten} />
        : <WeggelatenNoot namen={zonderScore} reden="geen vacaturegegevens per bedrijfstak voor deze sector" />}
      <MatchDuiding duiding={duiding} />
    </>
  )
}

// Een sector met onderdrukte diplomacellen (`onderdrukt`, #1342) heeft als aanbod een ondergrens: "ten minste" in de
// tooltip en de tabel, en de noot eronder noemt die sectoren.
function SupplyDemandChart({ gediplomeerdenPerSector, vacaturesPerSector, onderdrukt, duiding, dark }) {
  const chartData = useMemo(
    () => buildSupplyDemandData(gediplomeerdenPerSector, vacaturesPerSector, onderdrukt),
    [gediplomeerdenPerSector, vacaturesPerSector, onderdrukt],
  )

  if (!chartData) return null
  const { weggelaten, onderdrukt: ondergrens, ...barData } = chartData
  const { label } = darkColors(dark)
  const baseOpts = horizontalBarOpts(dark)
  const jaren = jarenTekst(duiding?.diplomajaren)
  return (
    <ChartCard
      title="Gediplomeerden en vacatures per sector"
      subtitle={`Gemiddeld aantal gediplomeerden per jaar tegenover de openstaande vacatures in de bedrijfstakken van de sector. Gediplomeerden: DUO${jaren ? `, diplomajaren ${jaren}` : ''}. Vacatures: ${cbsBron(duiding?.vacatures?.periode && `gemiddelde ${duiding.vacatures.periode}`, duiding?.vacatures?.voorlopig)}. Een bedrijfstak die bij meer sectoren hoort, telt per sector naar rato mee.`}
    >
      <VacatureBron periode={duiding?.vacatures?.periode} voorlopig={duiding?.vacatures?.voorlopig} gemiddelde ouderdomMaanden={duiding?.peildatum_ouderdom_maanden} verouderd={duiding?.verouderd} />
      <Grafiek soort="bar" data={barData} categorie="Sector" hoogte={staafHoogte(barData.labels, { perRij: 50, kader: 60, minimum: 200 })} options={{
          ...baseOpts,
          plugins: {
            ...baseOpts.plugins,
            legend: {
              display: true, position: 'top', labels: { color: label, boxWidth: 14 },
            },
          },
        }} />
      <OndergrensCategorieen onderdrukt={ondergrens} />
      <WeggelatenNoot namen={weggelaten} reden="geen gediplomeerden in de laatste drie jaar" />
    </ChartCard>
  )
}

function RoaNiveauTable({ roaPerNiveau, dark }) {
  if (!roaPerNiveau || Object.keys(roaPerNiveau).length === 0) return null
  const { label: tick } = darkColors(dark)
  const entries = Object.entries(roaPerNiveau)
  return (
    <ChartCard title="Arbeidsmarktpositie per niveau" subtitle="ROA — werkloosheid, vast dienstverband, buiten vakrichting">
      <TabelScroll label="Arbeidsmarktpositie per niveau" style={{ width: '100%', borderCollapse: 'collapse', fontSize: '.85rem', color: tick }}>
        <caption className="sr-only">Arbeidsmarktpositie per opleidingsniveau (ROA)</caption>
        <thead>
          <tr style={{ borderBottom: '2px solid var(--gray-200)' }}>
            <th scope="col" style={{ textAlign: 'left', padding: '6px 8px' }}>Niveau</th>
            <th scope="col" style={{ textAlign: 'right', padding: '6px 8px' }}>Werkloosheid</th>
            <th scope="col" style={{ textAlign: 'right', padding: '6px 8px' }}>Vast dienstverband</th>
            <th scope="col" style={{ textAlign: 'right', padding: '6px 8px' }}>Buiten vakrichting</th>
          </tr>
        </thead>
        <tbody>
          {entries.map(([niveau, vals]) => (
            <tr key={niveau} style={{ borderBottom: '1px solid var(--gray-100)' }}>
              <th scope="row" style={{ textAlign: 'left', fontWeight: 400, padding: '5px 8px' }}>{niveau}</th>
              <td style={{ textAlign: 'right', padding: '5px 8px' }}>{vals.werkloosheid != null ? `${fmt(vals.werkloosheid)}%` : '—'}</td>
              <td style={{ textAlign: 'right', padding: '5px 8px' }}>{vals.vast_dienstverband != null ? `${fmt(vals.vast_dienstverband)}%` : '—'}</td>
              <td style={{ textAlign: 'right', padding: '5px 8px' }}>{vals.buiten_vakrichting != null ? `${fmt(vals.buiten_vakrichting)}%` : '—'}</td>
            </tr>
          ))}
        </tbody>
      </TabelScroll>
    </ChartCard>
  )
}

export function InlineDashboardArbeidsmarkt({ instelling }) {
  const { data: matchData, loading, error, opnieuw } = useArbeidsmarktmatchDashboardData(instelling)
  const regio = useRegioDashboardData(instelling)
  const regioData = regio.data
  const dark = useDarkMode()
  const gaten = gatenVan([matchData, { niet_beschikbaar: gatenVan([regioData], REGIO_BRONNEN) }])
  const allesOpnieuw = () => { opnieuw(); regio.opnieuw() }
  const bronnen = bronnenVan([matchData, { bronnen: bronnenVan([regioData], REGIO_BRONNEN) }])
  // Provincie en haar herkomst uit dezelfde payload (#904): de match zodra die er is, anders de regio.
  const plaats = matchData?.provincie ? matchData : regioData

  return (
    <DashboardShell instelling={instelling} loading={loading} data={matchData} error={error} onOpnieuw={opnieuw}>
      <div className="dashboard-content" style={{ padding: 24 }}>
        <RegioBadges instelling={instelling} provincie={plaats?.provincie} herkomst={plaats?.provincie_herkomst} arbeidsmarktregio={matchData?.arbeidsmarktregio || regioData?.arbeidsmarktregio} vacatures bron={bronBadge(bronnen)} />
        <NietGeladen onderdelen={gaten} onOpnieuw={allesOpnieuw} />

        <MatchScoreSection matchScore={matchData?.match_score} verhouding={matchData?.match_verhouding} weggelaten={matchData?.match_weggelaten} duiding={matchData?.match_duiding} dark={dark} />

        {/* De korte afdruk (#1540): gediplomeerden en vacatures per sector, met kop, bronregel en noten. */}
        <Kort>
          <SectionHeader title="Aanbod en vraag" subtitle="Gediplomeerden tegenover de vacatures in de bedrijfstakken van hun sector" />
          <SupplyDemandChart
            gediplomeerdenPerSector={matchData?.gediplomeerden_per_sector}
            vacaturesPerSector={matchData?.vacatures_per_sector}
            onderdrukt={matchData?.onderdrukt?.gediplomeerden_per_sector}
            duiding={matchData?.match_duiding}
            dark={dark}
          />
        </Kort>

        <SectionHeader title="Arbeidsmarktpositie" subtitle="ROA-indicatoren per opleidingsniveau" />
        <RoaNiveauTable roaPerNiveau={matchData?.roa_per_niveau} dark={dark} />

        <DeelLading titel="Vacatures en prognoses in de regio" loading={regio.loading} error={regio.error} onOpnieuw={regio.opnieuw} hoogte={480}>
          <RoaSection data={regioData} dark={dark} />
          <PrognoseSection data={regioData} />
          <VacatureSection data={regioData} provincie={regioData?.provincie} dark={dark} />
        </DeelLading>

        <DashboardSources sources={bronnen} />
      </div>
    </DashboardShell>
  )
}
