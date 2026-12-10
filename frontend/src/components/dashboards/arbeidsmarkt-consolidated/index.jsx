import { useMemo } from 'react'
import TabelScroll from '../../TabelScroll'
import { ROA_PER_SECTOR } from '../../../dashboardNamen'
import {
  useArbeidsmarktmatchDashboardData, useRegioDashboardData,
  useDarkMode, DashboardShell, Kort, SectionHeader, RegioBadges,
  RoaSection, PrognoseSection, VacatureSection, RoaSectorSection,
  darkColors, horizontalBarOpts, staafHoogte, ChartCard, Grafiek,
  DashboardSources, bronnenVan, bronBadge, buildSupplyDemandData, gedeeldeBedrijfstakkenToelichting, WeggelatenNoot,
  OndergrensCategorieen, NietGeladen, DeelLading, gatenVan, VacatureBron, KoppeltabelNoot, cbsBron, jarenTekst, fmt,
  heeftRoa, heeftPrognose, heeftVacatureaanbod,
  DashboardSamenvatting, Inhoudsopgave, SECTIE, samenvattingArbeidsmarkt,
} from '../shared/index'

// Van /api/dashboard/regio toont dit dashboard alleen de vacatures (CBS 83599NED, #1225) en de ROA-onderdelen en
// -bronnen; de DUO-gaten en -bronnen daarvan horen bij mijn instelling.
const REGIO_BRONNEN = ['CBS', 'ROA']
const AANBOD_EN_VRAAG = 'Aanbod en vraag'
const ARBEIDSMARKTPOSITIE = 'Arbeidsmarktpositie'

// Bovenaan staat het oordeel van ROA per opleidingssector (RoaSectorSection, #1541). Het dashboard leidt zelf geen
// oordeel af: de grafiek hieronder zet gediplomeerden en vacatures naast elkaar, als feiten zonder label.

// Een sector met onderdrukte diplomacellen (`onderdrukt`, #1342) heeft als aanbod een ondergrens: "ten minste" in de
// tooltip en de tabel, en de noot eronder noemt die sectoren.
// Een bedrijfstak die bij meer sectoren hoort, telt per sector naar rato mee; de waardentabel noemt dan het deel en de
// andere sectoren (`gedeelde_bedrijfstakken`).
function SupplyDemandChart({ gediplomeerdenPerSector, vacaturesPerSector, onderdrukt, gedeeld, duiding, dark }) {
  const chartData = useMemo(
    () => buildSupplyDemandData(gediplomeerdenPerSector, vacaturesPerSector, onderdrukt),
    [gediplomeerdenPerSector, vacaturesPerSector, onderdrukt],
  )
  const toelichting = useMemo(() => gedeeldeBedrijfstakkenToelichting(gedeeld), [gedeeld])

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
      <Grafiek soort="bar" data={barData} categorie="Sector" toelichting={toelichting} hoogte={staafHoogte(barData.labels, { perRij: 50, kader: 60, minimum: 200 })} options={{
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
      <KoppeltabelNoot koppeltabel={duiding?.koppeltabel} />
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
  // Provincie en haar herkomst uit dezelfde payload (#904): die van dit dashboard zodra die er is, anders de regio.
  const plaats = matchData?.provincie ? matchData : regioData
  const samenvatting = useMemo(() => samenvattingArbeidsmarkt(matchData, regioData), [matchData, regioData])
  // De inhoudsopgave (#1539): de zes secties, elk alleen als ze rendert. De ROA-secties en de vacatures komen uit de
  // regiolading: hun links staan er zodra die er is.
  const secties = [
    { id: SECTIE.aansluiting, titel: ROA_PER_SECTOR, toon: (matchData?.roa_per_sector?.rijen?.length || 0) > 0 },
    { id: SECTIE.aanbod, titel: AANBOD_EN_VRAAG, toon: buildSupplyDemandData(matchData?.gediplomeerden_per_sector, matchData?.vacatures_per_sector) != null },
    { id: SECTIE.arbeidsmarktpositie, titel: ARBEIDSMARKTPOSITIE, toon: Object.keys(matchData?.roa_per_niveau || {}).length > 0 },
    { id: SECTIE.roa, titel: 'Landelijk referentiekader (ROA)', toon: heeftRoa(regioData) },
    { id: SECTIE.prognose, titel: 'Arbeidsmarktprognose tot 2030 (ROA)', toon: heeftPrognose(regioData) },
    { id: SECTIE.vacatures, titel: 'Vacatureaanbod in de provincie', toon: heeftVacatureaanbod(regioData) },
  ]

  return (
    <DashboardShell instelling={instelling} loading={loading} data={matchData} error={error} onOpnieuw={opnieuw}>
      <div className="dashboard-content" style={{ padding: 24 }}>
        <RegioBadges instelling={instelling} provincie={plaats?.provincie} herkomst={plaats?.provincie_herkomst} arbeidsmarktregio={matchData?.arbeidsmarktregio || regioData?.arbeidsmarktregio} vacatures bron={bronBadge(bronnen)} />
        <NietGeladen onderdelen={gaten} onOpnieuw={allesOpnieuw} />
        <DashboardSamenvatting zinnen={samenvatting} />
        <Inhoudsopgave secties={secties} />

        <RoaSectorSection data={matchData} sectieId={SECTIE.aansluiting} />

        {/* De korte afdruk (#1540): gediplomeerden en vacatures per sector, met kop, bronregel en noten. */}
        <Kort>
          <SectionHeader id={SECTIE.aanbod} title={AANBOD_EN_VRAAG} subtitle="Gediplomeerden tegenover de vacatures in de bedrijfstakken van hun sector" />
          <SupplyDemandChart
            gediplomeerdenPerSector={matchData?.gediplomeerden_per_sector}
            vacaturesPerSector={matchData?.vacatures_per_sector}
            onderdrukt={matchData?.onderdrukt?.gediplomeerden_per_sector}
            gedeeld={matchData?.gedeelde_bedrijfstakken}
            duiding={matchData?.aanbod_vraag_duiding}
            dark={dark}
          />
        </Kort>

        <SectionHeader id={SECTIE.arbeidsmarktpositie} title={ARBEIDSMARKTPOSITIE} subtitle="ROA-indicatoren per opleidingsniveau" />
        <RoaNiveauTable roaPerNiveau={matchData?.roa_per_niveau} dark={dark} />

        <DeelLading titel="Vacatures en prognoses in de regio" loading={regio.loading} error={regio.error} onOpnieuw={regio.opnieuw} hoogte={480}>
          <RoaSection data={regioData} dark={dark} sectieId={SECTIE.roa} />
          <PrognoseSection data={regioData} sectieId={SECTIE.prognose} />
          <VacatureSection data={regioData} provincie={regioData?.provincie} dark={dark} sectieId={SECTIE.vacatures} />
        </DeelLading>

        <DashboardSources sources={bronnen} />
      </div>
    </DashboardShell>
  )
}
